"""Prompt-strategy comparison on the same windows (zero-shot, few-shot, CoT, role).

Report:
    Prompt engineering (M2). Feeds ``artifacts/<run_id>/strategy_comparison.json``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ilqs.core.models import MNQ, InstrumentSpec, WindowLabel
from ilqs.core.seeds import stable_seed
from ilqs.eval.estimates import (
    Estimate,
    EvalResult,
    MeanEstimate,
    Proportion,
    pct_ci,
    pval,
    verdict,
)
from ilqs.eval.experiments.common import mcnemar_flags, one_per_window, select
from ilqs.eval.records import CallRecord, is_hit, pnl_ticks
from ilqs.eval.stats import (
    holm,
)

# ── strategy comparison ──────────────────────────────────────────────────────


class StrategyRow(Estimate):
    """One prompt strategy's directional performance."""

    strategy: str
    hit_rate: Proportion
    pnl_ticks: MeanEstimate
    mcnemar_vs_first_p: float | None


class StrategyComparisonResult(EvalResult):
    """Hit rate and P&L per prompt strategy on the same windows."""

    framing: str
    rows: list[StrategyRow]


def strategy_comparison(
    records: Sequence[CallRecord],
    labels: Mapping[str, WindowLabel],
    strategies: Sequence[str],
    *,
    seed: int,
    alpha: float = 0.05,
    n_boot: int = 2000,
    spec: InstrumentSpec = MNQ,
) -> StrategyComparisonResult:
    """Compare prompt strategies (zero-shot, few-shot, CoT, role) on the same windows.

    Args:
        records: Strategy-arm records (one framing, sample 0).
        labels: Labels by window id.
        strategies: Strategies to compare; the first is the reference.
        seed: Bootstrap seed.
        alpha: Significance level.
        n_boot: Bootstrap replicates.
        spec: Instrument.

    Returns:
        One row per strategy; ``p_value`` is the smallest Holm-adjusted exact
        McNemar p (hit versus miss, each strategy against the first).

    Report:
        Prompt-engineering comparison (M2). Different prompting techniques on
        the same windows; a technique that helps should raise the hit rate
        beyond what the McNemar test attributes to chance.
    """
    frm = records[0].framing if records else ""
    per: dict[str, dict[str, CallRecord]] = {
        s: {
            w: r
            for w, r in one_per_window(select(records, strategy=s)).items()
            if r.ok and w in labels
        }
        for s in strategies
    }
    first = per.get(strategies[0], {}) if strategies else {}
    rows: list[StrategyRow] = []
    raw_p: list[float] = []
    for s in strategies:
        calls = per[s]
        hits = {
            w: is_hit(r.direction, labels[w].move_points)
            for w, r in calls.items()
            if r.is_directional
        }
        pnl = [
            pnl_ticks(r.direction, labels[w].move_points, spec)
            for w, r in calls.items()
            if r.is_directional
        ]
        mc: float | None = None
        if s != strategies[0]:
            common = sorted(set(calls) & set(first))
            ref = [is_hit(first[w].direction, labels[w].move_points) for w in common]
            mine = [is_hit(calls[w].direction, labels[w].move_points) for w in common]
            mc = mcnemar_flags(mine, ref) if common else None
            if mc is not None:
                raw_p.append(mc)
        rows.append(
            StrategyRow(
                strategy=s,
                hit_rate=Proportion.of_flags(list(hits.values()), alpha),
                pnl_ticks=MeanEstimate.of(
                    pnl, seed=stable_seed("strategy", seed, s), n_boot=n_boot, alpha=alpha
                ),
                mcnemar_vs_first_p=mc,
            )
        )
    p = min(holm(raw_p)) if raw_p else None
    scored = [r for r in rows if r.hit_rate.n]
    if not scored:
        text = "No strategy had scored directional calls, so strategies were not compared."
    else:
        best = max(scored, key=lambda r: r.hit_rate.estimate or 0.0)
        text = (
            f"The best prompt strategy was {best.strategy} at {pct_ci(best.hit_rate)}, and the "
            "differences between strategies are "
            + verdict(p, alpha, "significant", "not significant")
            + f" after Holm correction ({pval(p)})."
        )
    return StrategyComparisonResult(
        test="strategy_comparison",
        null_hypothesis="Every prompt strategy has the same hit rate as the first.",
        n=max((r.hit_rate.n for r in rows), default=0),
        p_value=p,
        interpretation=text,
        framing=frm,
        rows=rows,
    )
