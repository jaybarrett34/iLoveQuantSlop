"""Side test: does the LLM read next-hour volatility better than a baseline?

Report:
    Volatility side test (trade-tape ``ml_risk``: predict risk, not direction).
    Feeds ``artifacts/<run_id>/volatility.json``.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping

from ilqs.core.models import WindowLabel
from ilqs.eval.estimates import (
    Estimate,
    EvalResult,
    Proportion,
    pct,
    pct_ci,
    pval,
)
from ilqs.eval.experiments.common import mcnemar_flags
from ilqs.eval.stats import (
    binomial_test,
)

# ── volatility side test ─────────────────────────────────────────────────────


class VolSource(Estimate):
    """One predictor of above-median next-hour volatility."""

    source: str
    accuracy: Proportion
    p_value: float | None
    predicted_high_rate: float | None
    mcnemar_vs_llm_p: float | None = None


class VolatilityResult(EvalResult):
    """Above/below-median next-hour realized volatility, LLM against baselines."""

    median_threshold: float | None
    sources: list[VolSource]


def volatility_side(
    predictions: Mapping[str, Mapping[str, bool]],
    labels: Mapping[str, WindowLabel],
    *,
    alpha: float = 0.05,
    llm_source: str = "llm",
    llm_asked: int = 0,
) -> VolatilityResult:
    """Volatility side test: who predicts above-median next-hour realized volatility?

    The target is ``realized_vol_next_hour`` above its median over the labelled
    windows. Each source is scored on the windows it predicted; the LLM is
    compared with every baseline by exact McNemar on the windows both predicted.

    Args:
        predictions: Source name to {window_id: predicted high?}.
        labels: Labels by window id; windows without a realized volatility are skipped.
        alpha: Significance level for the wording.
        llm_source: Which source is the LLM.
        llm_asked: Volatility questions put to the LLM, usable or not, so a run
            whose answers all failed to parse is not reported as "not asked".

    Returns:
        The result; ``p_value`` is the LLM's one-sided binomial test against 50%.

    Report:
        Side test. Volatility clusters, so a simple persistence rule usually
        predicts it well; this asks whether the LLM reads risk better than it
        reads direction (trade-tape ``ml_risk``: predict risk, not direction).
    """
    vols = {
        w: lab.realized_vol_next_hour
        for w, lab in labels.items()
        if lab.realized_vol_next_hour is not None
    }
    thr = statistics.median(vols.values()) if vols else None
    truth = {w: v > thr for w, v in vols.items()} if thr is not None else {}
    correct = {
        s: {w: pred == truth[w] for w, pred in pr.items() if w in truth}
        for s, pr in predictions.items()
    }
    llm = correct.get(llm_source)
    sources: list[VolSource] = []
    for s, pr in predictions.items():
        acc = Proportion.of_flags(list(correct[s].values()), alpha)
        mc: float | None = None
        if llm is not None and s != llm_source:
            common = sorted(set(llm) & set(correct[s]))
            if common:
                mc = mcnemar_flags([llm[w] for w in common], [correct[s][w] for w in common])
        highs = [v for w, v in pr.items() if w in truth]
        sources.append(
            VolSource(
                source=s,
                accuracy=acc,
                p_value=binomial_test(acc.k, acc.n, 0.5) if acc.n else None,
                predicted_high_rate=sum(highs) / len(highs) if highs else None,
                mcnemar_vs_llm_p=mc,
            )
        )
    head = next((v for v in sources if v.source == llm_source), None)
    others = [v for v in sources if v.source != llm_source and v.accuracy.n]
    best = max(others, key=lambda v: v.accuracy.estimate or 0.0, default=None)
    if not truth:
        text = "No window had a next-hour realized volatility label, so the side test was not run."
    elif head is None or not head.accuracy.n:
        why = (
            f"The LLM gave no usable answer to {llm_asked} volatility questions"
            if llm_asked
            else "The LLM was not asked"
        )
        text = (
            f"{why}; the best baseline ({best.source}) classified next-hour "
            f"volatility correctly {pct_ci(best.accuracy)}."
            if best
            else f"{why}, and no baseline prediction was available."
        )
    else:
        text = (
            f"The LLM classified next-hour volatility as above or below the median correctly "
            f"{pct_ci(head.accuracy)}"
            + (
                f", against {pct(best.accuracy.estimate)} for the {best.source} baseline"
                if best
                else ""
            )
            + f" ({pval(head.p_value)} against 50%)."
        )
    return VolatilityResult(
        test="volatility_side",
        null_hypothesis="The LLM's accuracy is at most 50%.",
        n=head.accuracy.n if head else 0,
        p_value=head.p_value if head else None,
        interpretation=text,
        median_threshold=thr,
        sources=sources,
    )
