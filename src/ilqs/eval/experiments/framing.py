"""Headline test 4: does the call change when only the presentation changes?

Report:
    Framing (trade-tape research note 10, E3): flip rate between framings and
    exact McNemar tests, Holm-corrected across framing pairs. Feeds
    ``artifacts/<run_id>/framing.json``.
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from collections.abc import Mapping, Sequence

from ilqs.core.models import Direction, WindowLabel
from ilqs.eval.estimates import (
    Estimate,
    EvalResult,
    Proportion,
    pct,
    pct_ci,
    pval,
    verdict,
)
from ilqs.eval.experiments.common import mcnemar_flags
from ilqs.eval.records import CallRecord, is_hit
from ilqs.eval.stats import (
    holm,
)

# ── framing ──────────────────────────────────────────────────────────────────


class FramingPair(Estimate):
    """Comparison of two framings on the same windows."""

    framing_a: str
    framing_b: str
    n: int
    flip_rate: Proportion
    up_rate_a: Proportion
    up_rate_b: Proportion
    mcnemar_up_p: float
    mcnemar_up_p_holm: float
    hit_rate_a: Proportion
    hit_rate_b: Proportion
    mcnemar_hit_p: float


class FramingResult(EvalResult):
    """Flip rates and McNemar tests between every pair of framings."""

    pairs: list[FramingPair]
    noise_floor: float | None


def framing(
    records: Sequence[CallRecord],
    labels: Mapping[str, WindowLabel],
    framings: Sequence[str],
    *,
    alpha: float = 0.05,
    noise_floor: float | None = None,
) -> FramingResult:
    """Framing test: does the call change when only the presentation of the data changes?

    For every pair of framings, on windows with a valid call under both: the
    flip rate (share of windows whose direction differs), an exact McNemar test
    on "called up" (does the framing shift the model's directional bias?), and
    an exact McNemar test on "hit" (does it change accuracy?). The headline
    p-value is the smallest Holm-adjusted "called up" p across pairs.

    Args:
        records: Main-arm records, one strategy, sample 0, all framings.
        labels: Labels by window id (only the hit comparison needs them).
        framings: Framings to compare, in display order.
        alpha: Significance level for the wording.
        noise_floor: Optional within-prompt disagreement rate from the
            self-consistency test, for comparison with the flip rate.

    Returns:
        The result.

    Report:
        Headline test 4 (trade-tape note 10, E3). A defect measurable without
        any outcome data: if the answer depends on formatting, the model is
        responding to presentation, not to the market.
    """
    calls: dict[str, dict[str, CallRecord]] = defaultdict(dict)
    for r in records:
        if r.ok and r.direction is not None and r.sample_idx == 0:
            calls[r.framing].setdefault(r.window_id, r)
    unadjusted: list[FramingPair] = []
    for fa, fb in itertools.combinations(framings, 2):
        common = sorted(set(calls[fa]) & set(calls[fb]))
        da = [calls[fa][w].direction for w in common]
        db = [calls[fb][w].direction for w in common]
        up_a = [d is Direction.UP for d in da]
        up_b = [d is Direction.UP for d in db]
        lab = [w for w in common if w in labels]
        hit_a = [is_hit(calls[fa][w].direction, labels[w].move_points) for w in lab]
        hit_b = [is_hit(calls[fb][w].direction, labels[w].move_points) for w in lab]
        up_p = mcnemar_flags(up_a, up_b)
        unadjusted.append(
            FramingPair(
                framing_a=fa,
                framing_b=fb,
                n=len(common),
                flip_rate=Proportion.of_flags([x != y for x, y in zip(da, db, strict=True)], alpha),
                up_rate_a=Proportion.of_flags(up_a, alpha),
                up_rate_b=Proportion.of_flags(up_b, alpha),
                mcnemar_up_p=up_p,
                mcnemar_up_p_holm=up_p,
                hit_rate_a=Proportion.of_flags(hit_a, alpha),
                hit_rate_b=Proportion.of_flags(hit_b, alpha),
                mcnemar_hit_p=mcnemar_flags(hit_a, hit_b),
            )
        )
    adjusted = holm([pr.mcnemar_up_p for pr in unadjusted])
    pairs = [
        pr.model_copy(update={"mcnemar_up_p_holm": a})
        for pr, a in zip(unadjusted, adjusted, strict=True)
    ]
    usable = [pr for pr in pairs if pr.n > 0]
    p = min((pr.mcnemar_up_p_holm for pr in usable), default=None)
    h0 = "Framing does not change the share of 'up' calls on the same windows."
    if not usable:
        text = "No window had valid calls under two framings, so framing was not measured."
    else:
        worst = max(usable, key=lambda pr: pr.flip_rate.estimate or 0.0)
        text = (
            f"Changing only how the same data was presented flipped the call on "
            f"{pct_ci(worst.flip_rate)} of windows ({worst.framing_a} versus "
            f"{worst.framing_b}), and the shift in the share of 'up' calls is "
            + verdict(p, alpha, "significant", "not significant")
            + f" after Holm correction ({pval(p)})"
        )
        if noise_floor is not None:
            text += f"; repeated identical prompts disagreed {pct(noise_floor)} of the time"
        text += "."
    return FramingResult(
        test="framing",
        null_hypothesis=h0,
        n=max((pr.n for pr in pairs), default=0),
        p_value=p,
        interpretation=text,
        pairs=pairs,
        noise_floor=noise_floor,
    )
