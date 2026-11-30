"""Headline test 3: does the model agree with itself on identical input?

Report:
    Self-consistency (trade-tape research note 10, E2): majority agreement and
    entropy over N samples per window, with a permutation test. Feeds
    ``artifacts/<run_id>/self_consistency.json``.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence

import numpy as np

from ilqs.core.seeds import stable_seed
from ilqs.eval.estimates import (
    EvalResult,
    MeanEstimate,
    pct,
    pval,
    verdict,
)
from ilqs.eval.records import CallRecord
from ilqs.eval.stats import (
    entropy,
    majority_share,
    permutation_pvalue,
)

# ── self-consistency ─────────────────────────────────────────────────────────


class ConsistencyResult(EvalResult):
    """Agreement of the model with itself over repeated identical prompts."""

    n_windows: int
    samples_per_window: float | None
    majority_agreement: MeanEstimate
    entropy_bits: MeanEstimate
    max_entropy_bits: float
    pairwise_disagreement: MeanEstimate
    confidence_sd: MeanEstimate
    direction_mix: dict[str, int]
    cached_share: float | None
    n_perm: int


def _groups(records: Iterable[CallRecord]) -> dict[tuple[str, str, str], list[CallRecord]]:
    out: dict[tuple[str, str, str], list[CallRecord]] = defaultdict(list)
    for r in records:
        out[(r.window_id, r.strategy, r.framing)].append(r)
    return out


def _pairwise_disagreement(labels: Sequence[str]) -> float:
    n = len(labels)
    same = sum(c * (c - 1) for c in Counter(labels).values())
    return 1.0 - same / (n * (n - 1))


def self_consistency(
    records: Sequence[CallRecord],
    *,
    seed: int,
    n_perm: int = 2000,
    n_boot: int = 2000,
    alpha: float = 0.05,
) -> ConsistencyResult:
    """Self-consistency test over N samples of the same prompt per window.

    The p-value is a permutation test (trade-tape ``permutation_test``): pool all
    answers, reshuffle them across windows keeping each window's sample count,
    and ask how often the shuffled mean majority agreement reaches the observed
    one. A small p means answers depend on the window, not just on the model's
    general bias; a model that always says "up" is perfectly consistent and
    still gets p = 1.

    Args:
        records: The consistency arm's records (several samples per window).
        seed: Permutation and bootstrap seed.
        n_perm: Permutations.
        n_boot: Bootstrap replicates.
        alpha: Significance level for the wording.

    Returns:
        The result.

    Report:
        Headline test 3 (trade-tape note 10, E2). The rate at which a model
        disagrees with itself on identical input is a noise floor that bounds
        any signal it could carry.
    """
    groups = {
        k: [r for r in v if r.ok and r.direction is not None] for k, v in _groups(records).items()
    }
    answers = [[str(r.direction) for r in g] for g in groups.values() if len(g) >= 2]
    confs = [
        [float(r.confidence) for r in g if r.confidence is not None]
        for g in groups.values()
        if len(g) >= 2
    ]
    h0 = "Answers are exchangeable across windows (the window does not drive the call)."

    def est(values: Sequence[float], name: str) -> MeanEstimate:
        return MeanEstimate.of(values, seed=stable_seed(name, seed), n_boot=n_boot, alpha=alpha)

    agree = [majority_share(a) for a in answers]
    observed = statistics.fmean(agree) if agree else 0.0
    p: float | None = None
    if answers:
        g = np.random.default_rng(stable_seed("consistency_perm", seed))
        pooled = np.array([x for a in answers for x in a])
        sizes = np.cumsum([len(a) for a in answers])[:-1]
        null = []
        for _ in range(n_perm):
            parts = np.split(g.permutation(pooled), sizes)
            null.append(statistics.fmean(majority_share(list(part)) for part in parts))
        p = permutation_pvalue(observed, null)
    cached = [r.cached for r in records]
    cached_share = sum(cached) / len(cached) if cached else None
    majority = est(agree, "agree")
    if not answers:
        text = "No window had two or more valid samples, so self-consistency was not measured."
    else:
        text = (
            f"Over {len(answers)} windows the model's samples agreed with their own majority "
            f"{pct(majority.mean)} of the time on identical input, and that agreement "
            + verdict(p, alpha, "depends on the window", "does not depend on the window")
            + f" ({pval(p)}, permutation test)"
        )
        if cached_share and cached_share > 0.5:
            text += "; most samples came from the response cache, so agreement may be inflated"
        text += "."
    return ConsistencyResult(
        test="self_consistency",
        null_hypothesis=h0,
        n=sum(len(a) for a in answers),
        p_value=p,
        interpretation=text,
        n_windows=len(answers),
        samples_per_window=statistics.fmean(len(a) for a in answers) if answers else None,
        majority_agreement=majority,
        entropy_bits=est([entropy(a) for a in answers], "entropy"),
        max_entropy_bits=math.log2(3),
        pairwise_disagreement=est([_pairwise_disagreement(a) for a in answers], "pairwise"),
        confidence_sd=est([statistics.stdev(c) for c in confs if len(c) >= 2], "conf_sd"),
        direction_mix=dict(Counter(x for a in answers for x in a)),
        cached_share=cached_share,
        n_perm=n_perm,
    )
