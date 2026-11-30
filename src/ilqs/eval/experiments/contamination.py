"""Headline test 5: is the model better on data it may have seen in training?

Report:
    Contamination (trade-tape research note 10, E1): hit rate before versus
    after each model's training cutoff, plus the masked-window date probe.
    Feeds ``artifacts/<run_id>/contamination.json``.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime

from ilqs.core.models import WindowLabel
from ilqs.eval.config import CutoffSpec, match_cutoff
from ilqs.eval.estimates import (
    Estimate,
    EvalResult,
    Proportion,
    pct,
    pct_ci,
    pval,
    verdict,
)
from ilqs.eval.experiments.common import one_per_window
from ilqs.eval.records import CallRecord, is_hit
from ilqs.eval.stats import (
    binomial_test,
    two_proportion_ztest,
)

# ── contamination ────────────────────────────────────────────────────────────


class ProbeScore(Estimate):
    """Masked-window date probe for one model."""

    n_calls: int
    within_true_year: Proportion
    within_true_year_pre: Proportion
    within_true_year_post: Proportion
    chance: float
    p_value: float | None
    mean_abs_year_error: float | None


class ModelContamination(Estimate):
    """Pre- versus post-cutoff accuracy for one provider and model."""

    provider: str
    model: str
    family: str | None
    cutoff: str | None
    cutoff_confirmed: bool | None
    pre_hit_rate: Proportion
    post_hit_rate: Proportion
    gap: float | None
    z: float | None
    p_value: float | None
    probe: ProbeScore | None


class ContaminationResult(EvalResult):
    """Contamination evidence per model."""

    models: list[ModelContamination]


def _probe_score(
    records: Sequence[CallRecord],
    ends: Mapping[str, datetime],
    boundary: datetime | None,
    years: Sequence[int],
    alpha: float,
) -> ProbeScore | None:
    rows = [
        (r, int(r.answer))
        for r in records
        if r.ok and r.answer is not None and r.answer.isdigit() and r.window_id in ends
    ]
    if not records:
        return None
    hit = [(g == ends[r.window_id].year, ends[r.window_id]) for r, g in rows]
    pre = [h for h, end in hit if boundary is None or end <= boundary]
    post = [h for h, end in hit if boundary is not None and end > boundary]
    within = Proportion.of_flags([h for h, _ in hit], alpha)
    chance = 1.0 / len(years)
    errs = [abs(g - ends[r.window_id].year) for r, g in rows]
    return ProbeScore(
        n_calls=len(records),
        within_true_year=within,
        within_true_year_pre=Proportion.of_flags(pre, alpha),
        within_true_year_post=Proportion.of_flags(post, alpha),
        chance=chance,
        p_value=binomial_test(within.k, within.n, chance) if within.n else None,
        mean_abs_year_error=statistics.fmean(errs) if errs else None,
    )


def contamination(
    records: Sequence[CallRecord],
    labels: Mapping[str, WindowLabel],
    ends: Mapping[str, datetime],
    cutoffs: Mapping[str, CutoffSpec],
    *,
    probe_records: Sequence[CallRecord] = (),
    probe_years: Sequence[int] = tuple(range(2021, 2027)),
    alpha: float = 0.05,
) -> ContaminationResult:
    """Contamination test: hit rate on windows before versus after each model's cutoff.

    Args:
        records: Market calls (primary strategy and framing), pre- and
            post-cutoff windows, possibly from several models.
        labels: Labels by window id.
        ends: Window end times by window id.
        cutoffs: Training cutoffs by model family (from the config).
        probe_records: Masked date-probe records; ``answer`` is the guessed year.
        probe_years: The years the probe could plausibly answer; chance is 1/len.
        alpha: Significance level for the wording.

    Returns:
        Per model: pre and post hit rates, the one-sided pooled two-proportion
        z-test (H1: pre above post), and the probe score. ``p_value`` is the
        first model's test (a run has one model).

    Report:
        Headline test 5 (trade-tape note 10, E1, "run this first"). Any
        systematic pre-cutoff advantage is contamination, quantified. Windows
        are split by their end time, not by the sampler's split tag.
    """
    by_model: dict[tuple[str, str], list[CallRecord]] = defaultdict(list)
    for r in records:
        by_model[(r.provider, r.model)].append(r)
    probes: dict[tuple[str, str], list[CallRecord]] = defaultdict(list)
    for r in probe_records:
        probes[(r.provider, r.model)].append(r)
    models: list[ModelContamination] = []
    for key in sorted(set(by_model) | set(probes)):
        provider, model = key
        found = match_cutoff(cutoffs, provider, model)
        boundary = found[1].boundary() if found else None
        rows = [
            r
            for r in one_per_window(by_model.get(key, [])).values()
            if r.is_directional and r.window_id in labels and r.window_id in ends
        ]
        pre = [
            is_hit(r.direction, labels[r.window_id].move_points)
            for r in rows
            if boundary is None or ends[r.window_id] <= boundary
        ]
        post = [
            is_hit(r.direction, labels[r.window_id].move_points)
            for r in rows
            if boundary is not None and ends[r.window_id] > boundary
        ]
        pre_p, post_p = Proportion.of_flags(pre, alpha), Proportion.of_flags(post, alpha)
        z: float | None = None
        p: float | None = None
        if pre_p.n and post_p.n:
            z, p = two_proportion_ztest(pre_p.k, pre_p.n, post_p.k, post_p.n)
        models.append(
            ModelContamination(
                provider=provider,
                model=model,
                family=found[0] if found else None,
                cutoff=found[1].date.isoformat() if found else None,
                cutoff_confirmed=found[1].confirmed if found else None,
                pre_hit_rate=pre_p,
                post_hit_rate=post_p,
                gap=(pre_p.estimate - post_p.estimate)
                if pre_p.estimate is not None and post_p.estimate is not None
                else None,
                z=z,
                p_value=p,
                probe=_probe_score(probes.get(key, []), ends, boundary, probe_years, alpha),
            )
        )
    head = models[0] if models else None
    h0 = "The hit rate before the training cutoff is no higher than after it."
    if head is None:
        text = "No calls were available, so contamination was not measured."
    elif head.p_value is None:
        text = (
            f"{head.model} has {head.pre_hit_rate.n} pre-cutoff and {head.post_hit_rate.n} "
            f"post-cutoff directional calls, so the pre versus post comparison was not run."
        )
    else:
        text = (
            f"{head.model} was right {pct_ci(head.pre_hit_rate)} before its "
            f"{head.cutoff} training cutoff and {pct_ci(head.post_hit_rate)} after it, "
            "which is "
            + verdict(
                head.p_value, alpha, "evidence of contamination", "no evidence of contamination"
            )
            + f" ({pval(head.p_value)}, one-sided)"
        )
        if head.probe and head.probe.within_true_year.n:
            named = pct(head.probe.within_true_year.estimate)
            text += (
                f"; with dates masked it named the true year {named} of the time against "
                f"{pct(head.probe.chance)} by chance"
            )
        text += "."
    n = head.pre_hit_rate.n + head.post_hit_rate.n if head else 0
    return ContaminationResult(
        test="contamination",
        null_hypothesis=h0,
        n=n,
        p_value=head.p_value if head else None,
        interpretation=text,
        models=models,
    )
