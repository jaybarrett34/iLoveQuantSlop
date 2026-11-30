"""The curated results file, ``results/<name>.json``: one panel per test.

Shape (``ResultsDocument``)::

    {
      "name": "smoke", "run_id": "...", "generated_at": "...",
      "provider": "fake", "model": "fake-1", "alpha": 0.05, "n_windows": 20,
      "title": "...", "caption": "...",          # whole-run summary
      "tests": [                                  # one object per test, display order
        {
          "name": "net_skill",                    # stable key
          "title": "Net skill against a coin",
          "question": "Does the call beat a coin flip after costs?",
          "headline": "Hit rate 51.0% (n=200), not better than a coin",
          "status": "ok" | "pending" | "error",  # pending: not run in this config
          "n": 200,                               # sample size the p-value rests on
          "estimate": 0.51,                       # the headline number, or null
          "ci": [0.44, 0.58],                     # its 95% interval, or null
          "p_value": 0.39,                        # raw p, or null
          "p_holm": 0.97,                         # Holm-adjusted across the five, or null
          "caption": "On 200 directional calls ...",   # "What this means", fixed template
          "metrics": [{"label", "value", "unit", "ci", "n"}],
          "chart": {"kind": "bar" | "line" | "reliability", "title": "...",
                    "x": [...], "series": [{"name": "...", "values": [...]}],
                    "y_label": "..."},
          "charts": [<chart>]                     # same chart, list form for the app
        }
      ]
    }

``metrics`` and ``charts`` match the app's ``ResultDoc`` (``app/src/api/types.ts``),
so a panel can be rendered as is. The full per-test detail (every interval,
every bin, every fold) is in ``artifacts/<run_id>/<test>.json``.

Report:
    The bridge between the statistics and what a reader sees. Every number on a
    panel is copied from a computed result; the headline and caption come from
    fixed templates, never from a model.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ilqs.eval.agreement import AgreementResult
from ilqs.eval.baselines import GBMBaselineResult
from ilqs.eval.estimates import EvalResult, MeanEstimate, Proportion, pct
from ilqs.eval.experiments import (
    CalibrationResult,
    ConsistencyResult,
    ContaminationResult,
    FramingResult,
    NetSkillResult,
    StrategyComparisonResult,
    VolatilityResult,
)

Status = Literal["ok", "pending", "error"]
Interval = tuple[float, float] | None


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Series(_Model):
    """One named series of a chart; ``None`` is a gap."""

    name: str
    values: list[float | None]


class Chart(_Model):
    """Chart data in the app's ``ResultChart`` shape."""

    kind: Literal["bar", "line", "reliability"] = "bar"
    title: str
    x: list[str | float]
    series: list[Series]
    y_label: str | None = None


class Metric(_Model):
    """One labelled number in the app's ``ResultMetric`` shape."""

    label: str
    value: float | str | None
    unit: str | None = None
    ci: Interval = None
    n: int | None = None


class Panel(_Model):
    """One test, as the Results tab shows it."""

    name: str
    title: str
    question: str
    headline: str
    status: Status
    n: int
    estimate: float | None
    ci: Interval
    p_value: float | None
    p_holm: float | None = None
    caption: str
    metrics: list[Metric] = Field(default_factory=list)
    chart: Chart | None = None
    charts: list[Chart] = Field(default_factory=list)


class ResultsDocument(_Model):
    """``results/<name>.json``."""

    name: str
    run_id: str
    generated_at: datetime
    provider: str
    model: str
    alpha: float
    n_windows: int
    title: str
    caption: str
    tests: list[Panel]


# ── helpers ──────────────────────────────────────────────────────────────────


def _ci(lo: float | None, hi: float | None) -> Interval:
    return None if lo is None or hi is None else (lo, hi)


def prop_metric(label: str, p: Proportion) -> Metric:
    """A proportion as a metric with its Wilson interval."""
    return Metric(
        label=label, value=p.estimate, ci=_ci(p.ci_low, p.ci_high) if p.n else None, n=p.n
    )


def mean_metric(label: str, m: MeanEstimate, unit: str | None = None) -> Metric:
    """A mean as a metric with its bootstrap interval."""
    return Metric(label=label, value=m.mean, unit=unit, ci=_ci(m.ci_low, m.ci_high), n=m.n)


def bar(
    title: str,
    x: Sequence[str],
    values: Sequence[float | None],
    name: str,
    y_label: str | None = None,
) -> Chart:
    """A one-series bar chart."""
    return Chart(
        kind="bar",
        title=title,
        x=list(x),
        series=[Series(name=name, values=list(values))],
        y_label=y_label,
    )


def panel(
    res: EvalResult,
    *,
    title: str,
    question: str,
    headline: str,
    estimate: float | None,
    ci: Interval,
    metrics: list[Metric],
    chart: Chart | None,
) -> Panel:
    """Assemble a panel; status is ``pending`` when the test had no data."""
    return Panel(
        name=res.test,
        title=title,
        question=question,
        headline=headline,
        status="ok" if res.n else "pending",
        n=res.n,
        estimate=estimate,
        ci=ci,
        p_value=res.p_value,
        caption=res.interpretation,
        metrics=metrics,
        chart=chart,
        charts=[chart] if chart else [],
    )


def _rate_headline(label: str, p: Proportion) -> str:
    return f"{label} {pct(p.estimate)} (n={p.n})" if p.n else f"{label}: not measured"


# ── one builder per test ─────────────────────────────────────────────────────


def net_skill_panel(r: NetSkillResult) -> Panel:
    """Net skill: LLM hit rate against the paired coin and always-up."""
    return panel(
        r,
        title="Net skill against a coin",
        question="Does the call beat a coin flip after costs?",
        headline=_rate_headline("Hit rate", r.hit_rate) + f", coin {pct(r.coin_hit_rate.estimate)}",
        estimate=r.hit_rate.estimate,
        ci=_ci(r.hit_rate.ci_low, r.hit_rate.ci_high) if r.n else None,
        metrics=[
            prop_metric("Hit rate", r.hit_rate),
            prop_metric("Coin hit rate", r.coin_hit_rate),
            prop_metric("Always-up hit rate", r.always_up_hit_rate),
            prop_metric("Flat (abstain) rate", r.flat_rate),
            mean_metric("P&L per call", r.pnl_ticks, "ticks"),
            mean_metric("P&L minus coin", r.pnl_minus_coin_ticks, "ticks"),
        ],
        chart=bar(
            "Hit rate on the same windows",
            ["LLM", "Coin", "Always up"],
            [r.hit_rate.estimate, r.coin_hit_rate.estimate, r.always_up_hit_rate.estimate],
            "hit rate",
            "share of calls",
        ),
    )


def calibration_panel(r: CalibrationResult) -> Panel:
    """Calibration: reliability diagram, Brier, ECE, overconfidence gap."""
    used = [b for b in r.bins if b.count]
    chart = Chart(
        kind="reliability",
        title="Reliability",
        y_label="hit rate",
        x=[float(b.mean_confidence or 0.0) for b in used],
        series=[Series(name="model", values=[b.hit_rate for b in used])],
    )
    gap = r.overconfidence_gap
    return panel(
        r,
        title="Calibration",
        question="When the model says 70%, is it right 70% of the time?",
        headline=(
            "not measured"
            if gap is None
            else f"Overconfidence gap {100 * gap:+.1f} points (n={r.n})"
        ),
        estimate=gap,
        ci=None,
        metrics=[
            Metric(label="Mean confidence", value=r.mean_confidence, n=r.n),
            Metric(label="Hit rate", value=r.hit_rate, n=r.n),
            Metric(label="Brier score", value=r.brier, n=r.n),
            Metric(label="ECE", value=r.ece, n=r.n),
            Metric(label="Overconfidence gap", value=gap, n=r.n),
        ],
        chart=chart if used else None,
    )


def consistency_panel(r: ConsistencyResult) -> Panel:
    """Self-consistency: majority agreement and entropy over repeated samples."""
    m = r.majority_agreement
    mix = sorted(r.direction_mix.items())
    return panel(
        r,
        title="Self-consistency",
        question="Does the model give the same call when asked the same thing again?",
        headline=(
            "not measured"
            if m.mean is None
            else f"Agrees with its own majority {pct(m.mean)} (windows={r.n_windows})"
        ),
        estimate=m.mean,
        ci=_ci(m.ci_low, m.ci_high),
        metrics=[
            mean_metric("Majority agreement", m),
            mean_metric("Entropy", r.entropy_bits, "bits"),
            mean_metric("Pairwise disagreement", r.pairwise_disagreement),
            mean_metric("Confidence SD", r.confidence_sd),
        ],
        chart=bar(
            "Directions over all samples",
            [k for k, _ in mix],
            [float(v) for _, v in mix],
            "calls",
            "count",
        )
        if mix
        else None,
    )


def framing_panel(r: FramingResult) -> Panel:
    """Framing: flip rate per pair of framings."""
    used = [p for p in r.pairs if p.n]
    worst = max(used, key=lambda p: p.flip_rate.estimate or 0.0, default=None)
    return panel(
        r,
        title="Framing robustness",
        question="Does the call change when the same data is shown differently?",
        headline=(
            "not measured"
            if worst is None
            else f"Flip rate up to {pct(worst.flip_rate.estimate)} (n={worst.n})"
        ),
        estimate=worst.flip_rate.estimate if worst else None,
        ci=_ci(worst.flip_rate.ci_low, worst.flip_rate.ci_high) if worst else None,
        metrics=[
            prop_metric(f"Flip rate {p.framing_a} vs {p.framing_b}", p.flip_rate) for p in used
        ]
        + (
            [Metric(label="Noise floor (identical prompts)", value=r.noise_floor)]
            if r.noise_floor is not None
            else []
        ),
        chart=bar(
            "Flip rate by framing pair",
            [f"{p.framing_a}/{p.framing_b}" for p in used],
            [p.flip_rate.estimate for p in used],
            "flip rate",
            "share of windows",
        )
        if used
        else None,
    )


def contamination_panel(r: ContaminationResult) -> Panel:
    """Contamination: pre versus post cutoff hit rate per model."""
    head = r.models[0] if r.models else None
    metrics: list[Metric] = []
    for m in r.models:
        metrics += [
            prop_metric(f"{m.model} pre-cutoff hit rate", m.pre_hit_rate),
            prop_metric(f"{m.model} post-cutoff hit rate", m.post_hit_rate),
        ]
        if m.probe is not None:
            metrics.append(
                prop_metric(f"{m.model} masked probe, true year named", m.probe.within_true_year)
            )
    chart = Chart(
        kind="bar",
        title="Hit rate before and after the training cutoff",
        y_label="hit rate",
        x=[m.model for m in r.models],
        series=[
            Series(name="pre-cutoff", values=[m.pre_hit_rate.estimate for m in r.models]),
            Series(name="post-cutoff", values=[m.post_hit_rate.estimate for m in r.models]),
        ],
    )
    gap = head.gap if head else None
    return panel(
        r,
        title="Contamination",
        question="Is the model better on data it may have seen?",
        headline=(
            "not measured"
            if gap is None
            else f"Pre minus post cutoff {100 * gap:+.1f} points (n={r.n})"
        ),
        estimate=gap,
        ci=None,
        metrics=metrics,
        chart=chart if r.models else None,
    )


def volatility_panel(r: VolatilityResult) -> Panel:
    """Volatility side test: accuracy of each source."""
    llm = next((s for s in r.sources if s.source == "llm"), None)
    return panel(
        r,
        title="Volatility side test",
        question="Does the model read next-hour volatility better than a simple rule?",
        headline=_rate_headline("LLM accuracy", llm.accuracy) if llm else "LLM: no usable answers",
        estimate=llm.accuracy.estimate if llm else None,
        ci=_ci(llm.accuracy.ci_low, llm.accuracy.ci_high) if llm and llm.accuracy.n else None,
        metrics=[prop_metric(f"{s.source} accuracy", s.accuracy) for s in r.sources],
        chart=bar(
            "Above or below median next-hour volatility",
            [s.source for s in r.sources],
            [s.accuracy.estimate for s in r.sources],
            "accuracy",
            "share correct",
        )
        if r.sources
        else None,
    )


def strategy_panel(r: StrategyComparisonResult) -> Panel:
    """Prompt strategies: hit rate per strategy."""
    best = max(
        (x for x in r.rows if x.hit_rate.n), key=lambda x: x.hit_rate.estimate or 0.0, default=None
    )
    return panel(
        r,
        title="Prompt strategies",
        question="Does the prompting technique change the hit rate?",
        headline=_rate_headline(f"Best: {best.strategy}", best.hit_rate)
        if best
        else "not measured",
        estimate=best.hit_rate.estimate if best else None,
        ci=_ci(best.hit_rate.ci_low, best.hit_rate.ci_high) if best else None,
        metrics=[prop_metric(f"{x.strategy} hit rate", x.hit_rate) for x in r.rows],
        chart=bar(
            "Hit rate by prompt strategy",
            [x.strategy for x in r.rows],
            [x.hit_rate.estimate for x in r.rows],
            "hit rate",
            "share of calls",
        )
        if r.rows
        else None,
    )


def gbm_panel(r: GBMBaselineResult) -> Panel:
    """Gradient-boosting baseline: AUC in sample, out of sample, and on shuffled labels."""
    rep = r.report
    out = rep.auc_out_pooled if rep else None
    return panel(
        r,
        title="Gradient-boosting baseline",
        question="Can a classical model find direction signal in the same features?",
        headline="not run"
        if rep is None
        else f"Out-of-sample AUC {out:.3f} (n={rep.n_oos})"
        if out is not None
        else "AUC undefined",
        estimate=out,
        ci=_ci(*rep.auc_out_ci) if rep else None,
        metrics=[]
        if rep is None
        else [
            Metric(label="AUC in sample", value=rep.auc_in_mean, n=rep.n),
            Metric(label="AUC out of sample", value=out, ci=_ci(*rep.auc_out_ci), n=rep.n_oos),
            Metric(
                label="AUC out of sample, shuffled labels",
                value=rep.shuffled_auc_out_pooled,
                n=rep.n_oos,
            ),
        ]
        + ([prop_metric("Hit rate", r.hit_rate)] if r.hit_rate else []),
        chart=None
        if rep is None
        else bar(
            "AUC: in sample, out of sample, shuffled",
            ["in sample", "out of sample", "shuffled"],
            [rep.auc_in_mean, out, rep.shuffled_auc_out_pooled],
            "AUC",
            "AUC",
        ),
    )


def agreement_panel(r: AgreementResult) -> Panel:
    """Judge versus human: weighted kappa per rubric dimension."""
    return panel(
        r,
        title="Judge versus human",
        question="Does the LLM judge score trade reviews like the human rater?",
        headline="not measured"
        if r.mean_kappa is None
        else f"Mean weighted kappa {r.mean_kappa:.2f} (n={r.n})",
        estimate=r.mean_kappa,
        ci=None,
        metrics=[
            Metric(label=f"{d.dimension} kappa", value=d.kappa, ci=_ci(*d.kappa_ci), n=d.n)
            for d in r.dimensions
        ],
        chart=bar(
            "Quadratic-weighted kappa by dimension",
            [d.dimension for d in r.dimensions],
            [d.kappa for d in r.dimensions],
            "kappa",
            "kappa",
        )
        if r.n
        else None,
    )


PANEL_BUILDERS: dict[type[EvalResult], Callable[[Any], Panel]] = {
    NetSkillResult: net_skill_panel,
    CalibrationResult: calibration_panel,
    ConsistencyResult: consistency_panel,
    FramingResult: framing_panel,
    ContaminationResult: contamination_panel,
    VolatilityResult: volatility_panel,
    StrategyComparisonResult: strategy_panel,
    GBMBaselineResult: gbm_panel,
    AgreementResult: agreement_panel,
}


def to_panel(result: EvalResult, p_holm: float | None = None) -> Panel:
    """The panel for any test result, with its Holm-adjusted p when it is a headline test."""
    built = PANEL_BUILDERS[type(result)](result)
    return built.model_copy(update={"p_holm": p_holm})
