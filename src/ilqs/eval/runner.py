"""Experiment runner: plan the calls, run them with a concurrency limit, record, analyse, write.

The runner owns no data loading, prompt text or model client. They are injected:

- ``sample_windows(cfg) -> [(Window, WindowLabel)]`` (``ilqs.eval.sources``),
- ``build_prompt(window, strategy, framing) -> LLMRequest``; by default
  ``MarketCallPrompts`` over the llm package's templates, with few-shot
  examples from the sampled pool,
- an ``LLMProvider`` (``FakeProvider`` in tests and smoke runs), and optionally a
  ``fresh_provider`` without the response cache for repeat samples, because the
  cache key ignores the sample index and would otherwise return sample 0 again.

The side arms (masked date probe, volatility question) use eval's own default
builders in ``ilqs.eval.probe`` unless replacements are passed.

Report:
    The experiment harness (M2 prompt engineering at scale, M6 evaluation in
    production). One config produces ``artifacts/<run_id>/`` (frozen
    ``config.yaml``, ``events.jsonl``, ``calls.jsonl``, ``calls.csv``, one JSON
    per test, ``baselines.json``, ``results_full.json``, ``metrics.json``) and
    the curated ``results/<name>.json`` (shape in ``ilqs.eval.panels``) that the
    app's Results tab and the report read.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ilqs.core.artifacts import RunArtifacts, new_run_id
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import LLMRequest, LLMResult, LLMStatus, Window, WindowLabel
from ilqs.core.seeds import rng
from ilqs.eval.agreement import AgreementResult, agreement, read_human_scores, read_judge_scores
from ilqs.eval.analysis import ExperimentResults, analyze
from ilqs.eval.config import AgreementSpec, ArmSpec, ExperimentConfig
from ilqs.eval.probe import masked_probe_request, parse_vol, parse_year, vol_request
from ilqs.eval.prompting import MarketCallPrompts
from ilqs.eval.records import CallRecord, record_store
from ilqs.llm.base import LLMProvider

SampleWindows = Callable[[ExperimentConfig], Sequence[tuple[Window, WindowLabel]]]
BuildPrompt = Callable[[Window, str, str], LLMRequest]
BuildSide = Callable[[Window], LLMRequest]
OnEvent = Callable[[str, dict[str, Any]], None]

_log = get_logger("eval.runner")


@dataclass(frozen=True)
class Job:
    """One planned call."""

    arm: ArmSpec
    window: Window
    strategy: str
    framing: str
    sample_idx: int

    @property
    def key(self) -> tuple[str, str, str, str, int]:
        """Sort key: arm, window, strategy, framing, sample."""
        return (self.arm.name, self.window.window_id, self.strategy, self.framing, self.sample_idx)


@dataclass(frozen=True)
class RunSummary:
    """Where a finished run wrote its outputs."""

    run_id: str
    artifacts_dir: Path
    results_path: Path
    results: ExperimentResults


def arm_windows(
    arm: ArmSpec, pairs: Sequence[tuple[Window, WindowLabel]], seed: int
) -> list[Window]:
    """The windows an arm runs on: filter by split, then a seeded subset if the pool is larger.

    Args:
        arm: The arm.
        pairs: The sampled pool.
        seed: Experiment seed.

    Returns:
        Windows sorted by end time; at most ``arm.n_windows``.
    """
    pool = [w for w, _ in pairs if not arm.splits or w.split in arm.splits]
    if len(pool) > arm.n_windows:
        pick = rng("arm", seed, arm.name).choice(len(pool), size=arm.n_windows, replace=False)
        pool = [pool[i] for i in sorted(pick.tolist())]
    return sorted(pool, key=lambda w: (w.end, w.window_id))


def plan_jobs(cfg: ExperimentConfig, pairs: Sequence[tuple[Window, WindowLabel]]) -> list[Job]:
    """Expand every arm into individual calls.

    Args:
        cfg: The config.
        pairs: The sampled pool.

    Returns:
        Jobs, sorted by arm, window, strategy, framing and sample.
    """
    jobs: list[Job] = []
    for arm in cfg.arms:
        strategies = cfg.arm_strategies(arm) if arm.kind == "call" else ["-"]
        framings = cfg.arm_framings(arm) if arm.kind == "call" else ["-"]
        for w in arm_windows(arm, pairs, cfg.seed):
            for s in strategies:
                for f in framings:
                    jobs.extend(Job(arm, w, s, f, i) for i in range(arm.n_samples))
    return sorted(jobs, key=lambda j: j.key)


def load_agreement(
    spec: AgreementSpec, *, seed: int, n_boot: int, alpha: float
) -> AgreementResult | None:
    """Judge-versus-human agreement from the configured files.

    Args:
        spec: Paths to the human CSV and the judge JSONL.
        seed: Bootstrap seed.
        n_boot: Bootstrap replicates.
        alpha: Two-sided error rate.

    Returns:
        The result over whatever ids both files share (n may be 0, which the
        panel shows as pending); None when the human file does not exist.
    """
    if not spec.human.exists():
        return None
    human = read_human_scores(spec.human)
    judge = read_judge_scores(spec.judge) if spec.judge and spec.judge.exists() else {}
    return agreement(human, judge, seed=seed, n_boot=n_boot, alpha=alpha)


class Runner:
    """Runs one experiment config end to end.

    Args:
        cfg: The experiment config.
        provider: The model backend.
        sample_windows: Returns the (window, label) pool for the config.
        artifacts_root: Parent folder of run folders (``Settings.artifacts_dir``).
        results_root: Folder for curated results (``Settings.results_dir``).
        build_prompt: MarketCall request builder; ``MarketCallPrompts`` over the
            sampled pool when omitted.
        fresh_provider: Uncached backend for repeat samples (``sample_idx > 0``);
            ``provider`` when omitted.
        build_probe: Masked date-probe request builder.
        build_vol: Volatility side-question builder.
        on_event: Optional callback for progress events (the CLI prints them as JSON lines).
        run_id: Fixed run id; a timestamped one by default.
        results_name: File stem under ``results_root``; the config name by default.
    """

    def __init__(
        self,
        cfg: ExperimentConfig,
        *,
        provider: LLMProvider,
        sample_windows: SampleWindows,
        artifacts_root: Path,
        results_root: Path,
        build_prompt: BuildPrompt | None = None,
        fresh_provider: LLMProvider | None = None,
        build_probe: BuildSide = masked_probe_request,
        build_vol: BuildSide = vol_request,
        on_event: OnEvent | None = None,
        run_id: str | None = None,
        results_name: str | None = None,
    ) -> None:
        self.cfg = cfg
        self.provider = provider
        self.fresh_provider = fresh_provider or provider
        self.sample_windows = sample_windows
        self.build_prompt = build_prompt
        self.build_probe = build_probe
        self.build_vol = build_vol
        self.artifacts_root = artifacts_root
        self.results_root = results_root
        self.on_event = on_event
        self.run_id = run_id or new_run_id(cfg.name)
        self.results_name = results_name or cfg.name

    # ── calls ────────────────────────────────────────────────────────────────

    def request_for(self, job: Job) -> LLMRequest:
        """The request for a job, with the config's temperature and a traceable tag.

        Raises:
            IlqsError: When the prompt cannot be built (for example few-shot with
                no eligible example); ``call`` records it as a failure.
        """
        if job.arm.kind == "probe":
            req = self.build_probe(job.window)
        elif job.arm.kind == "vol":
            req = self.build_vol(job.window)
        else:
            if self.build_prompt is None:
                raise IlqsError(ErrorCode.E_CONFIG, "no prompt builder; call run() or pass one")
            req = self.build_prompt(job.window, job.strategy, job.framing)
        update: dict[str, Any] = {
            "tag": "|".join(
                [
                    self.cfg.name,
                    job.arm.name,
                    job.window.window_id,
                    job.strategy,
                    job.framing,
                    f"s{job.sample_idx}",
                ]
            )
        }
        if self.cfg.temperature is not None and self.provider.supports_temperature:
            update["temperature"] = self.cfg.temperature
        return req.model_copy(update=update)

    def _failure(self, code: ErrorCode, detail: str) -> LLMResult:
        return LLMResult(
            provider=self.provider.name,
            model=self.provider.model,
            status=LLMStatus.PROVIDER_ERROR,
            error_code=str(code),
            error_detail=detail[:500],
        )

    def _complete(self, job: Job) -> LLMResult:
        try:
            req = self.request_for(job)
        except IlqsError as e:
            log_error(
                _log,
                e.code,
                "request not built",
                window=job.window.window_id,
                arm=job.arm.name,
                strategy=job.strategy,
                detail=e.message,
            )
            return self._failure(e.code, e.message)
        backend = self.fresh_provider if job.sample_idx > 0 else self.provider
        try:
            return backend.complete(req)
        except Exception as e:  # providers must not raise; record it as data if one does
            log_error(_log, ErrorCode.E_PROVIDER_ERROR, "provider raised", tag=req.tag, exc=repr(e))
            return self._failure(ErrorCode.E_PROVIDER_ERROR, repr(e))

    def call(self, job: Job) -> CallRecord:
        """Make one call and turn the result into a record."""
        result = self._complete(job)
        ids = {
            "window_id": job.window.window_id,
            "arm": job.arm.name,
            "strategy": job.strategy,
            "framing": job.framing,
            "sample_idx": job.sample_idx,
        }
        if job.arm.kind == "probe":
            year = parse_year(result.text) if result.status is LLMStatus.OK else None
            return CallRecord.from_answer(result, None if year is None else str(year), **ids)
        if job.arm.kind == "vol":
            vol = parse_vol(result.text) if result.status is LLMStatus.OK else None
            return CallRecord.from_answer(result, vol, **ids)
        return CallRecord.from_market_call(result, **ids)

    # ── run ──────────────────────────────────────────────────────────────────

    def _emit(self, art: RunArtifacts, event: str, **payload: Any) -> None:
        art.event(event, **payload)
        if self.on_event is not None:
            self.on_event(event, {"run_id": self.run_id, **payload})

    def execute(self, jobs: Sequence[Job], art: RunArtifacts) -> list[CallRecord]:
        """Run jobs on a thread pool of ``cfg.concurrency``, appending each record as it lands.

        Args:
            jobs: Planned calls.
            art: The run's artifact writer.

        Returns:
            Records in job order.
        """
        store = record_store(art.dir / "calls.jsonl")
        done: dict[tuple[str, str, str, str, int], CallRecord] = {}
        with ThreadPoolExecutor(max_workers=self.cfg.concurrency) as pool:
            futures = {pool.submit(self.call, j): j for j in jobs}
            for i, fut in enumerate(as_completed(futures), start=1):
                job, rec = futures[fut], fut.result()
                store.append(rec)
                done[job.key] = rec
                self._emit(
                    art,
                    "call",
                    n=i,
                    total=len(jobs),
                    arm=job.arm.name,
                    window_id=rec.window_id,
                    status=str(rec.status),
                )
        return [done[j.key] for j in jobs]

    def write(self, art: RunArtifacts, results: ExperimentResults) -> Path:
        """Write the per-test artifacts, metrics and the curated results file.

        Returns:
            Path of ``results/<results_name>.json``.
        """
        for name, res in results.test_results().items():
            art.write_json(f"{name}.json", res.model_dump(mode="json"))
        art.write_json(
            "baselines.json",
            {
                "gbm_direction": results.gbm_baseline.model_dump(mode="json"),
                "gbm_volatility": None
                if results.gbm_vol_baseline is None
                else results.gbm_vol_baseline.model_dump(mode="json"),
            },
        )
        art.write_json("results_full.json", results.model_dump(mode="json"))
        art.write_json(
            "metrics.json",
            {
                "headline": [h.model_dump(mode="json") for h in results.headline],
                "calls": results.calls.model_dump(mode="json"),
            },
        )
        self.results_root.mkdir(parents=True, exist_ok=True)
        path = self.results_root / f"{self.results_name}.json"
        path.write_text(results.document().model_dump_json(indent=2))
        return path

    def run(self) -> RunSummary:
        """Sample, plan, call, analyse and write every artifact.

        Returns:
            Paths of the outputs and the full results.
        """
        cfg = self.cfg
        pairs = list(self.sample_windows(cfg))
        if self.build_prompt is None:
            self.build_prompt = MarketCallPrompts(
                pairs, horizon_minutes=cfg.sample.horizon_minutes, n_examples=cfg.sample.n_examples
            )
        jobs = plan_jobs(cfg, pairs)
        with RunArtifacts(self.artifacts_root, self.run_id, cfg.model_dump(mode="json")) as art:
            self._emit(
                art,
                "run_start",
                name=cfg.name,
                provider=self.provider.name,
                model=self.provider.model,
                windows=len(pairs),
                calls=len(jobs),
            )
            records = self.execute(jobs, art)
            art.write_rows("calls.csv", [r.model_dump(mode="json") for r in records])
            agree = None
            if cfg.agreement is not None:
                agree = load_agreement(
                    cfg.agreement, seed=cfg.seed, n_boot=cfg.n_boot, alpha=cfg.alpha
                )
            results = analyze(
                cfg,
                records,
                pairs,
                run_id=self.run_id,
                provider=self.provider.name,
                model=self.provider.model,
                agreement=agree,
            )
            results_path = self.write(art, results)
            self._emit(
                art,
                "run_done",
                results=str(results_path),
                headline={h.test: h.p_holm for h in results.headline},
            )
        return RunSummary(
            run_id=self.run_id, artifacts_dir=art.dir, results_path=results_path, results=results
        )
