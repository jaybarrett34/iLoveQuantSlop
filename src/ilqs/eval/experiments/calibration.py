"""Headline test 2: does stated confidence match the realized hit rate?

Report:
    Calibration (trade-tape research note 10, E4): reliability bins, Brier
    score, ECE and the overconfidence gap. Feeds
    ``artifacts/<run_id>/calibration.json`` and the reliability chart.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence

from ilqs.core.models import WindowLabel
from ilqs.eval.estimates import (
    EvalResult,
    num,
    pct,
    pval,
    verdict,
)
from ilqs.eval.experiments.common import one_per_window
from ilqs.eval.records import CallRecord, is_hit
from ilqs.eval.stats import (
    ReliabilityBin,
    brier,
    calibration_in_the_large,
    ece,
    overconfidence_gap,
    reliability_bins,
)

# ── calibration ──────────────────────────────────────────────────────────────


class CalibrationResult(EvalResult):
    """Reliability of stated confidence on directional calls."""

    mean_confidence: float | None
    hit_rate: float | None
    brier: float | None
    brier_reference: float = 0.25
    brier_skill: float | None
    ece: float | None
    overconfidence_gap: float | None
    z: float | None
    bins: list[ReliabilityBin]


def calibration(
    records: Sequence[CallRecord],
    labels: Mapping[str, WindowLabel],
    *,
    alpha: float = 0.05,
    n_bins: int = 10,
) -> CalibrationResult:
    """Calibration test: does stated confidence match the realized hit rate?

    Args:
        records: One market call per window (primary strategy and framing).
        labels: Labels by window id.
        alpha: Significance level for the wording.
        n_bins: Equal-width reliability bins.

    Returns:
        Reliability bins, Brier score (and skill against a constant 0.5
        forecast), ECE, overconfidence gap; ``p_value`` is the two-sided
        observed-versus-expected test of calibration in the large.

    Report:
        Headline test 2 (trade-tape note 10, E4). A well-calibrated model with no
        edge is still a usable sizing input; an overconfident one is not.
    """
    rows = [
        r
        for r in one_per_window(records).values()
        if r.is_directional and r.confidence is not None and r.window_id in labels
    ]
    probs = [float(r.confidence) for r in rows if r.confidence is not None]
    outs = [1.0 if is_hit(r.direction, labels[r.window_id].move_points) else 0.0 for r in rows]
    bins = reliability_bins(probs, outs, n_bins)
    h0 = "Stated confidence equals the hit probability (calibrated in the large)."
    if not rows:
        return CalibrationResult(
            test="calibration",
            null_hypothesis=h0,
            n=0,
            p_value=None,
            interpretation="No directional calls with confidence and labels were available.",
            mean_confidence=None,
            hit_rate=None,
            brier=None,
            brier_skill=None,
            ece=None,
            overconfidence_gap=None,
            z=None,
            bins=bins,
        )
    b = brier(probs, outs)
    gap = overconfidence_gap(probs, outs)
    z, p = calibration_in_the_large(probs, outs)
    mean_conf = statistics.fmean(probs)
    hit = statistics.fmean(outs)
    side = "overconfident" if gap > 0 else "underconfident"
    text = (
        f"Across {len(rows)} directional calls the model stated {pct(mean_conf)} confidence "
        f"on average and was right {pct(hit)} of the time, a gap of "
        f"{num(100 * gap, 1)} points ({pval(p)}), so it is "
        + verdict(
            p, alpha, f"measurably {side}", "not measurably miscalibrated at this sample size"
        )
        + f"; Brier score {b:.3f} against 0.250 for always saying 50%."
    )
    return CalibrationResult(
        test="calibration",
        null_hypothesis=h0,
        n=len(rows),
        p_value=p,
        interpretation=text,
        mean_confidence=mean_conf,
        hit_rate=hit,
        brier=b,
        brier_skill=1 - b / 0.25,
        ece=ece(bins),
        overconfidence_gap=gap,
        z=z,
        bins=bins,
    )
