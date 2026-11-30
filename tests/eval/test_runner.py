"""End to end: config -> fake provider -> artifacts and the curated results file."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from ilqs.core.models import LLMRequest
from ilqs.core.settings import Settings
from ilqs.eval import cli
from ilqs.eval.analysis import HEADLINE_TESTS
from ilqs.eval.config import AgreementSpec, ExperimentConfig
from ilqs.eval.panels import ResultsDocument
from ilqs.eval.runner import Runner, RunSummary, plan_jobs
from ilqs.eval.sources import window_source
from ilqs.llm.base import FakeProvider

CONFIGS = Path(__file__).resolve().parents[2] / "configs"

PANEL_KEYS = {"title", "headline", "n", "estimate", "ci", "p_value", "caption", "chart"}


@pytest.fixture
def smoke(config_named: Callable[[str], ExperimentConfig], settings: Settings) -> ExperimentConfig:
    """The smoke config with the agreement inputs pointed into the test's tmp tree."""
    cfg = config_named("smoke")
    return cfg.model_copy(update={"agreement": AgreementSpec(human=settings.labels_dir / "x.csv")})


def _runner(cfg: ExperimentConfig, settings: Settings, **kw: Any) -> Runner:
    source = window_source(cfg.sample, settings, cfg.seed)
    return Runner(
        cfg,
        provider=kw.pop("provider", FakeProvider()),
        sample_windows=lambda c: source.pairs(c.sample, c.seed),
        artifacts_root=settings.artifacts_dir,
        results_root=settings.results_dir,
        run_id="test-run",
        **kw,
    )


@dataclass(frozen=True)
class SmokeRun:
    """One smoke run, shared by the tests that only read its outputs."""

    cfg: ExperimentConfig
    settings: Settings
    runner: Runner
    summary: RunSummary
    fresh: FakeProvider


@pytest.fixture(scope="module")
def smoke_run(tmp_path_factory: pytest.TempPathFactory) -> SmokeRun:
    root = tmp_path_factory.mktemp("smoke")
    settings = Settings(
        artifacts_dir=root / "artifacts",
        results_dir=root / "results",
        cache_dir=root / "cache",
        labels_dir=root / "labels",
        log_dir=root / "logs",
    )
    cfg = ExperimentConfig.from_yaml(CONFIGS / "smoke.yaml")
    cfg = cfg.model_copy(update={"agreement": AgreementSpec(human=root / "missing.csv")})
    fresh = FakeProvider()
    runner = _runner(cfg, settings, fresh_provider=fresh)
    return SmokeRun(cfg, settings, runner, runner.run(), fresh)


def test_run_writes_artifacts_and_results_document(smoke_run: SmokeRun) -> None:
    settings = smoke_run.settings
    run_dir = settings.artifacts_dir / "test-run"
    for name in ("config.yaml", "events.jsonl", "metrics.json", "calls.jsonl"):
        assert (run_dir / name).exists(), name
    assert yaml.safe_load((run_dir / "config.yaml").read_text())["name"] == "smoke"
    events = [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()]
    assert events[0]["event"] == "run_start"
    assert events[-1]["event"] == "run_done"

    raw = json.loads((settings.results_dir / "smoke.json").read_text())
    doc = ResultsDocument.model_validate(raw)
    assert smoke_run.summary.results_path == settings.results_dir / "smoke.json"
    assert [t.name for t in doc.tests][:5] == list(HEADLINE_TESTS)
    for t in raw["tests"]:
        assert set(t) >= PANEL_KEYS, t["name"]
    holm = [t.p_holm for t in doc.tests[:5] if t.p_value is not None]
    raw_p = [t.p_value for t in doc.tests[:5] if t.p_value is not None]
    assert holm
    assert all(h is not None and h >= p for h, p in zip(holm, raw_p, strict=True))


def test_every_planned_call_is_recorded(smoke_run: SmokeRun) -> None:
    pairs = smoke_run.runner.sample_windows(smoke_run.cfg)
    lines = (smoke_run.summary.artifacts_dir / "calls.jsonl").read_text().splitlines()
    planned = len(plan_jobs(smoke_run.cfg, pairs))
    assert len(lines) == planned == smoke_run.summary.results.calls.n


def test_repeat_samples_go_to_the_fresh_provider(smoke_run: SmokeRun) -> None:
    arm = smoke_run.cfg.arm("consistency")
    assert arm is not None
    assert len(smoke_run.fresh.calls) == arm.n_windows * (arm.n_samples - 1)


class _Exploding(FakeProvider):
    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        raise RuntimeError("boom")


def test_provider_that_raises_is_recorded_as_failures(
    smoke: ExperimentConfig, settings: Settings
) -> None:
    summary = _runner(smoke, settings, provider=_Exploding()).run()
    calls = summary.results.calls
    assert calls.n > 0
    assert calls.failure_rate.k == calls.n
    assert summary.results.net_skill.n == 0


def test_cli_run_with_provider_override(
    smoke: ExperimentConfig, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = smoke.model_dump(mode="json") | {"provider": "claude"}
    path = tmp_path / "smoke_claude.yaml"
    path.write_text(yaml.safe_dump(body))
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    result = CliRunner().invoke(cli.eval_app, ["run", str(path), "--provider", "fake"])
    assert result.exit_code == 0, result.output
    last = json.loads(result.stdout.strip().splitlines()[-1])
    assert last["event"] == "run_done"
    assert (settings.results_dir / "smoke-fake.json").exists()


def test_cli_rejects_an_invalid_config(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("name: BAD NAME\n")
    result = CliRunner().invoke(cli.eval_app, ["run", str(path)])
    assert result.exit_code == 1


def test_shipped_configs_validate_with_documented_sizes(
    config_named: Callable[[str], ExperimentConfig],
) -> None:
    full = config_named("full")
    assert full.sample.n_windows + full.sample.n_post_cutoff == 300
    main, strat, cons = full.arm("main"), full.arm("strategy"), full.arm("consistency")
    assert main
    assert strat
    assert cons
    assert (main.n_windows, len(full.arm_framings(main)), full.primary_strategy) == (300, 3, "cot")
    assert (strat.n_windows, len(full.arm_strategies(strat))) == (100, 4)
    assert (cons.n_windows, cons.n_samples) == (20, 10)
    assert str(full.cutoffs["claude"].date) == "2026-06-30"
    assert full.cutoffs["gemini"].confirmed is False
    assert config_named("pilot").arm("main").n_windows == 20  # type: ignore[union-attr]
    assert config_named("smoke").provider == "fake"
    assert {p.stem for p in CONFIGS.glob("*.yaml")} >= {"smoke", "pilot", "full"}
