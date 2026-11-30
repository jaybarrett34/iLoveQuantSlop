"""Turn a run's call records and window labels into the curated results document.

``analyze`` is pure: it can be rerun on a saved ``calls.jsonl`` without calling
any model, which is how results are regenerated after a fix to a statistic.

Report:
    ``ExperimentResults`` is the full record of a run
    (``artifacts/<run_id>/results_full.json``). Its ``headline`` list holds the
    five tests with raw and Holm-adjusted p-values. ``document()`` turns it into
    the curated ``results/<name>.json`` (see ``ilqs.eval.panels``).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from ilqs.core.models import Window, WindowLabel
from ilqs.eval.agreement import AgreementResult
from ilqs.eval.baselines import (
    ClassifierReport,
    GBMBaselineResult,
    gbm_direction_baseline,
    gbm_vol_baseline,
    persistence_vol_baseline,
    window_ends,
)
from ilqs.eval.config import (
    ARM_CONSISTENCY,
    ARM_MAIN,
    ARM_POST_CUTOFF,
    ARM_PROBE,
    ARM_STRATEGY,
    ARM_VOL,
    ExperimentConfig,
)
from ilqs.eval.estimates import Estimate, EvalResult
from ilqs.eval.experiments import (
    CalibrationResult,
    CallStats,
    ConsistencyResult,
    ContaminationResult,
    FramingResult,
    NetSkillResult,
    StrategyComparisonResult,
    VolatilityResult,
    calibration,
    call_stats,
    contamination,
    framing,
    net_skill,
    select,
    self_consistency,
    strategy_comparison,
    volatility_side,
)
from ilqs.eval.panels import ResultsDocument, to_panel
from ilqs.eval.records import CallRecord, label_index
from ilqs.eval.stats import holm

HEADLINE_TESTS = ("net_skill", "calibration", "self_consistency", "framing", "contamination")
"""The five headline tests, Holm-corrected together, in display order."""


class HeadlineTest(Estimate):
    """One of the five headline tests with its Holm-adjusted p-value."""

    test: str
    null_hypothesis: str
    n: int
    p_value: float | None
    p_holm: float | None
    reject: bool | None
    interpretation: str


class ExperimentResults(Estimate):
    """The curated results of one experiment run (``results/<name>.json``)."""

    name: str
    run_id: str
    generated_at: datetime
    provider: str
    model: str
    alpha: float
    n_windows: int
    config: dict[str, Any]
    headline: list[HeadlineTest]
    net_skill: NetSkillResult
    calibration: CalibrationResult
    self_consistency: ConsistencyResult
    framing: FramingResult
    contamination: ContaminationResult
    strategy_comparison: StrategyComparisonResult
    volatility: VolatilityResult
    gbm_baseline: GBMBaselineResult
    gbm_vol_baseline: ClassifierReport | None
    agreement: AgreementResult | None = None
    calls: CallStats

    def test_results(self) -> dict[str, EvalResult]:
        """Every test result by name, in display order (headline five first)."""
        out: dict[str, EvalResult] = {
            "net_skill": self.net_skill,
            "calibration": self.calibration,
            "self_consistency": self.self_consistency,
            "framing": self.framing,
            "contamination": self.contamination,
            "strategy_comparison": self.strategy_comparison,
            "volatility": self.volatility,
            "gbm_baseline": self.gbm_baseline,
        }
        if self.agreement is not None:
            out["judge_agreement"] = self.agreement
        return out

    def document(self) -> ResultsDocument:
        """The curated ``results/<name>.json``: one panel per test."""
        holm_by_test = {h.test: h.p_holm for h in self.headline}
        rejected = [h.test for h in self.headline if h.reject]
        caption = (
            f"{len(self.headline)} headline tests on {self.n_windows} windows, Holm-corrected "
            f"at {self.alpha:g}: "
            + (
                ", ".join(rejected) + " rejected the null."
                if rejected
                else "none rejected the null."
            )
        )
        return ResultsDocument(
            name=self.name,
            run_id=self.run_id,
            generated_at=self.generated_at,
            provider=self.provider,
            model=self.model,
            alpha=self.alpha,
            n_windows=self.n_windows,
            title=f"Can an LLM read the market? ({self.provider}/{self.model})",
            caption=caption,
            tests=[to_panel(r, holm_by_test.get(r.test)) for r in self.test_results().values()],
        )


def holm_headline(results: Sequence[EvalResult], alpha: float) -> list[HeadlineTest]:
    """Holm-correct the p-values of the headline tests that ran.

    Args:
        results: The five headline results, in display order.
        alpha: Family-wise error rate.

    Returns:
        One entry per result; tests without a p-value get None and are left out
        of the correction family.
    """
    ran = [r for r in results if r.p_value is not None]
    adjusted = dict(
        zip((r.test for r in ran), holm([float(r.p_value or 0.0) for r in ran]), strict=True)
    )
    out: list[HeadlineTest] = []
    for r in results:
        adj = adjusted.get(r.test)
        out.append(
            HeadlineTest(
                test=r.test,
                null_hypothesis=r.null_hypothesis,
                n=r.n,
                p_value=r.p_value,
                p_holm=adj,
                reject=None if adj is None else adj <= alpha,
                interpretation=r.interpretation,
            )
        )
    return out


def analyze(
    cfg: ExperimentConfig,
    records: Sequence[CallRecord],
    pairs: Sequence[tuple[Window, WindowLabel]],
    *,
    run_id: str,
    provider: str,
    model: str,
    agreement: AgreementResult | None = None,
) -> ExperimentResults:
    """Compute every test, the baselines and the Holm-corrected headline.

    Args:
        cfg: The experiment config.
        records: All call records of the run.
        pairs: The sampled (window, label) pairs.
        run_id: Run id, for traceability.
        provider: Provider name.
        model: Model id.
        agreement: Judge-versus-human agreement, when the config asks for it.

    Returns:
        The full results of the run.
    """
    labels = label_index(lab for _, lab in pairs)
    ends = window_ends(pairs)
    a, b, seed = cfg.alpha, cfg.n_boot, cfg.seed
    ps, pf = cfg.primary_strategy, cfg.primary_framing
    main = select(records, arms=[ARM_MAIN], strategy=ps, framing=pf, sample_idx=0)
    consistency = self_consistency(
        select(records, arms=[ARM_CONSISTENCY]), seed=seed, n_perm=cfg.n_perm, n_boot=b, alpha=a
    )
    main_arm = cfg.arm(ARM_MAIN)
    frames = cfg.arm_framings(main_arm) if main_arm else [pf]
    strat_arm = cfg.arm(ARM_STRATEGY)
    strategies = cfg.arm_strategies(strat_arm) if strat_arm else [ps]
    strat_framing = cfg.arm_framings(strat_arm)[0] if strat_arm else pf
    skill = net_skill(main, labels, seed=seed, alpha=a, n_boot=b)
    calib = calibration(main, labels, alpha=a, n_bins=cfg.n_bins)
    frame = framing(
        select(records, arms=[ARM_MAIN], strategy=ps, sample_idx=0),
        labels,
        frames,
        alpha=a,
        noise_floor=consistency.pairwise_disagreement.mean,
    )
    contam = contamination(
        select(records, arms=[ARM_MAIN, ARM_POST_CUTOFF], strategy=ps, framing=pf, sample_idx=0),
        labels,
        ends,
        cfg.cutoffs,
        probe_records=select(records, arms=[ARM_PROBE]),
        probe_years=cfg.probe_years,
        alpha=a,
    )
    strat = strategy_comparison(
        select(records, arms=[ARM_STRATEGY], framing=strat_framing, sample_idx=0),
        labels,
        strategies,
        seed=seed,
        alpha=a,
        n_boot=b,
    )
    vol_preds: dict[str, dict[str, bool]] = {}
    llm_vol = {
        r.window_id: r.answer == "high"
        for r in select(records, arms=[ARM_VOL])
        if r.ok and r.answer in ("high", "low")
    }
    if llm_vol:
        vol_preds["llm"] = llm_vol
    vol_preds["persistence"] = persistence_vol_baseline([w for w, _ in pairs])
    gbm_vol, gbm_vol_preds = gbm_vol_baseline(pairs, spec=cfg.gbm, seed=seed)
    if gbm_vol_preds:
        vol_preds["gbm"] = gbm_vol_preds
    gbm, _ = gbm_direction_baseline(pairs, spec=cfg.gbm, seed=seed, alpha=a, n_boot=b)
    return ExperimentResults(
        name=cfg.name,
        run_id=run_id,
        generated_at=datetime.now(UTC),
        provider=provider,
        model=model,
        alpha=a,
        n_windows=len(pairs),
        config=cfg.model_dump(mode="json"),
        headline=holm_headline([skill, calib, consistency, frame, contam], a),
        net_skill=skill,
        calibration=calib,
        self_consistency=consistency,
        framing=frame,
        contamination=contam,
        strategy_comparison=strat,
        volatility=volatility_side(
            vol_preds, labels, alpha=a, llm_asked=len(select(records, arms=[ARM_VOL]))
        ),
        gbm_baseline=gbm,
        gbm_vol_baseline=gbm_vol,
        agreement=agreement,
        calls=call_stats(records),
    )
