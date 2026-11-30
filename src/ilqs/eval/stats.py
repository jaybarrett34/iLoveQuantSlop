"""Statistical primitives for the evaluation. Pure functions, no I/O, no LLM.

Every function here is checked in ``tests/eval/test_stats.py`` against an
independent reference (SciPy, statsmodels, scikit-learn) or a hand-worked
textbook value. The implementations use only the standard library and NumPy so
that the references really are independent.

The normal quantile is Acklam's rational approximation, ported from trade-tape
(``src/tradetape/stats.py``, MIT, same author). The permutation test follows
trade-tape's add-one convention so a p-value is never reported as 0.

Report:
    This module is the "statistics are code" rule made concrete (STYLE.md). No
    number in the results comes from a model; every interval, p-value and
    score is computed here, deterministically, with a seed where resampling is
    involved. Course link: evaluation of generative AI outputs (M2, M5).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Hashable, Sequence

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

# ── normal distribution ──────────────────────────────────────────────────────

_A = (
    -3.969683028665376e01,
    2.209460984245205e02,
    -2.759285104469687e02,
    1.383577518672690e02,
    -3.066479806614716e01,
    2.506628277459239e00,
)
_B = (
    -5.447609879822406e01,
    1.615858368580409e02,
    -1.556989798598866e02,
    6.680131188771972e01,
    -1.328068155288572e01,
)
_C = (
    -7.784894002430293e-03,
    -3.223964580411365e-01,
    -2.400758277161838e00,
    -2.549732539343734e00,
    4.374664141464968e00,
    2.938163982698783e00,
)
_D = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00)


def norm_sf(z: float) -> float:
    """Upper tail of the standard normal, P(Z >= z).

    Args:
        z: Standard normal score.

    Returns:
        Probability in [0, 1].
    """
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def norm_ppf(p: float) -> float:
    """Inverse standard normal CDF (Acklam, absolute error below 1.15e-9).

    Args:
        p: Probability strictly between 0 and 1.

    Returns:
        The z with P(Z <= z) = p.

    Raises:
        ValueError: If ``p`` is outside (0, 1).
    """
    if not 0.0 < p < 1.0:
        raise ValueError(f"norm_ppf domain is (0, 1), got {p}")
    lo, hi = 0.02425, 1 - 0.02425
    if p < lo or p > hi:
        q = math.sqrt(-2 * math.log(p if p < lo else 1 - p))
        num = ((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5]
        den = (((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1
        return num / den if p < lo else -num / den
    q = p - 0.5
    r = q * q
    num = (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q
    den = ((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1
    return num / den


# ── proportions ──────────────────────────────────────────────────────────────


def wilson_interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion.

    Args:
        k: Successes.
        n: Trials. ``n == 0`` gives the uninformative interval (0, 1).
        alpha: Two-sided error rate; 0.05 gives a 95% interval.

    Returns:
        (low, high), both in [0, 1].

    Report:
        Used for every hit rate. Preferred to the normal interval because n is
        small and rates can sit near 0 or 1 (trade-tape note 107).
    """
    if n == 0:
        return 0.0, 1.0
    if not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    z = norm_ppf(1 - alpha / 2)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _binom_logpmf(i: int, n: int, p: float) -> float:
    return (
        math.lgamma(n + 1)
        - math.lgamma(i + 1)
        - math.lgamma(n - i + 1)
        + i * math.log(p)
        + (n - i) * math.log1p(-p)
    )


def _binom_tail(lo: int, hi: int, n: int, p: float) -> float:
    """P(lo <= X <= hi) for X ~ Binomial(n, p)."""
    lo, hi = max(lo, 0), min(hi, n)
    if lo > hi:
        return 0.0
    if p <= 0.0:
        return 1.0 if lo == 0 else 0.0
    if p >= 1.0:
        return 1.0 if hi == n else 0.0
    return min(1.0, math.fsum(math.exp(_binom_logpmf(i, n, p)) for i in range(lo, hi + 1)))


def binomial_test(k: int, n: int, p0: float = 0.5) -> float:
    """Exact one-sided binomial test, H1: success rate above ``p0``.

    Args:
        k: Successes.
        n: Trials.
        p0: Null success rate.

    Returns:
        P(X >= k) under Binomial(n, p0). 1.0 when n is 0.

    Report:
        The net-skill test: is the hit rate above a coin's 50%? One-sided
        because only skill above chance is interesting.
    """
    if n == 0:
        return 1.0
    return _binom_tail(k, n, n, p0)


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided McNemar test on the discordant counts of a paired 2x2 table.

    Args:
        b: Pairs that were positive under A and negative under B.
        c: Pairs that were negative under A and positive under B.

    Returns:
        min(1, 2 * P(X <= min(b, c))) with X ~ Binomial(b + c, 0.5); 1.0 if no
        discordant pairs.

    Report:
        Framing test: on the same windows, does the share of correct (or "up")
        calls change between two framings?
    """
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2.0 * _binom_tail(0, min(b, c), n, 0.5))


def two_proportion_ztest(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float]:
    """Pooled two-proportion z-test, one-sided H1: rate 1 above rate 2.

    Args:
        k1: Successes in group 1 (for contamination: pre-cutoff hits).
        n1: Trials in group 1.
        k2: Successes in group 2 (post-cutoff hits).
        n2: Trials in group 2.

    Returns:
        (z, p_value). p is 1.0 and z is 0.0 when either group is empty or the
        pooled variance is zero.
    """
    if n1 == 0 or n2 == 0:
        return 0.0, 1.0
    pooled = (k1 + k2) / (n1 + n2)
    var = pooled * (1 - pooled) * (1 / n1 + 1 / n2)
    if var <= 0:
        return 0.0, 1.0
    z = (k1 / n1 - k2 / n2) / math.sqrt(var)
    return z, norm_sf(z)


# ── calibration ──────────────────────────────────────────────────────────────


class ReliabilityBin(BaseModel):
    """One bin of a reliability diagram. Bins are right-closed, like scikit-learn's."""

    model_config = ConfigDict(frozen=True)

    lower: float
    upper: float
    count: int
    mean_confidence: float | None
    hit_rate: float | None


def _as_float(x: Sequence[float]) -> FloatArray:
    return np.asarray(x, dtype=np.float64)


def _check_pair(probs: FloatArray, outcomes: FloatArray) -> None:
    if probs.shape != outcomes.shape:
        raise ValueError("probs and outcomes must have the same length")
    if probs.size and (float(np.min(probs)) < 0 or float(np.max(probs)) > 1):
        raise ValueError("probabilities must lie in [0, 1]")


def brier(probs: Sequence[float], outcomes: Sequence[float]) -> float:
    """Brier score: mean squared error between stated probability and the 0/1 outcome.

    Args:
        probs: Stated probabilities in [0, 1].
        outcomes: 1 for a hit, 0 for a miss.

    Returns:
        Score in [0, 1]; lower is better. A constant 0.5 forecast scores 0.25.
    """
    p, o = _as_float(probs), _as_float(outcomes)
    _check_pair(p, o)
    if p.size == 0:
        raise ValueError("brier needs at least one forecast")
    return float(np.mean((p - o) ** 2))


def reliability_bins(
    probs: Sequence[float], outcomes: Sequence[float], n_bins: int = 10
) -> list[ReliabilityBin]:
    """Equal-width reliability bins over [0, 1].

    Args:
        probs: Stated probabilities.
        outcomes: 0/1 outcomes, aligned with ``probs``.
        n_bins: Number of equal-width bins.

    Returns:
        ``n_bins`` bins, empty ones included with ``None`` rates.
    """
    p, o = _as_float(probs), _as_float(outcomes)
    _check_pair(p, o)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ids = np.searchsorted(edges[1:-1], p, side="left")
    out: list[ReliabilityBin] = []
    for b in range(n_bins):
        m = ids == b
        cnt = int(m.sum())
        out.append(
            ReliabilityBin(
                lower=float(edges[b]),
                upper=float(edges[b + 1]),
                count=cnt,
                mean_confidence=float(p[m].mean()) if cnt else None,
                hit_rate=float(o[m].mean()) if cnt else None,
            )
        )
    return out


def ece(bins: Sequence[ReliabilityBin]) -> float:
    """Expected calibration error: count-weighted mean |hit rate - confidence| over bins.

    Args:
        bins: Output of ``reliability_bins``.

    Returns:
        ECE in [0, 1]; 0 is perfect calibration at this binning.
    """
    total = sum(b.count for b in bins)
    if total == 0:
        raise ValueError("ece needs at least one forecast")
    return math.fsum(
        b.count / total * abs(b.hit_rate - b.mean_confidence)
        for b in bins
        if b.count and b.hit_rate is not None and b.mean_confidence is not None
    )


def overconfidence_gap(probs: Sequence[float], outcomes: Sequence[float]) -> float:
    """Mean stated confidence minus realized hit rate.

    Args:
        probs: Stated probabilities.
        outcomes: 0/1 outcomes.

    Returns:
        Positive when the model claims more than it delivers.
    """
    p, o = _as_float(probs), _as_float(outcomes)
    _check_pair(p, o)
    if p.size == 0:
        raise ValueError("overconfidence_gap needs at least one forecast")
    return float(p.mean() - o.mean())


def calibration_in_the_large(
    probs: Sequence[float], outcomes: Sequence[float]
) -> tuple[float, float]:
    """Observed-versus-expected test of calibration in the large (two-sided).

    Under H0 (the stated probabilities are the true hit probabilities and calls
    are independent), the hit count has mean sum(p) and variance sum(p(1-p)).

    Args:
        probs: Stated probabilities.
        outcomes: 0/1 outcomes.

    Returns:
        (z, p_value) with z = (sum p - sum o) / sqrt(sum p(1-p)); positive z means
        overconfident. p is 1.0 when the variance is zero.
    """
    p, o = _as_float(probs), _as_float(outcomes)
    _check_pair(p, o)
    var = float(np.sum(p * (1 - p)))
    if var <= 0:
        return 0.0, 1.0
    z = float((p.sum() - o.sum()) / math.sqrt(var))
    return z, min(1.0, 2 * norm_sf(abs(z)))


# ── agreement and spread ─────────────────────────────────────────────────────


def entropy(labels: Sequence[Hashable], base: float = 2.0) -> float:
    """Shannon entropy of the empirical distribution of ``labels``.

    Args:
        labels: Observed answers, e.g. the directions from N samples of one window.
        base: Log base; 2 gives bits (max log2(3) = 1.585 for three directions).

    Returns:
        Entropy, 0 when every label is the same.
    """
    if not labels:
        raise ValueError("entropy needs at least one label")
    n = len(labels)
    return -math.fsum(c / n * math.log(c / n, base) for c in Counter(labels).values())


def majority_share(labels: Sequence[Hashable]) -> float:
    """Share of answers equal to the most common answer.

    Args:
        labels: Observed answers for one input.

    Returns:
        Fraction in [1/len(set), 1].
    """
    if not labels:
        raise ValueError("majority_share needs at least one label")
    return Counter(labels).most_common(1)[0][1] / len(labels)


def cohen_kappa_weighted(
    a: Sequence[int], b: Sequence[int], categories: Sequence[int] = (1, 2, 3, 4, 5)
) -> float:
    """Quadratic-weighted Cohen's kappa for ordinal ratings.

    Args:
        a: Ratings from rater A (for example the human).
        b: Ratings from rater B (the LLM judge), aligned with ``a``.
        categories: The ordered rating scale.

    Returns:
        Kappa in [-1, 1]; NaN when the expected disagreement is zero (both
        raters used one identical category throughout), where kappa is undefined.

    Report:
        Judge-versus-human agreement (M5, LLM-as-judge). Quadratic weights give
        partial credit for near misses on the 1 to 5 scale.
    """
    if len(a) != len(b):
        raise ValueError("rating lists must be aligned")
    if not a:
        raise ValueError("kappa needs at least one pair")
    index = {c: i for i, c in enumerate(categories)}
    k = len(categories)
    obs = np.zeros((k, k))
    for x, y in zip(a, b, strict=True):
        obs[index[x], index[y]] += 1
    obs /= obs.sum()
    expected = np.outer(obs.sum(axis=1), obs.sum(axis=0))
    i, j = np.indices((k, k))
    w = ((i - j) / (k - 1)) ** 2
    denom = float((w * expected).sum())
    if denom == 0:
        return float("nan")
    return 1.0 - float((w * obs).sum()) / denom


# ── multiple testing ─────────────────────────────────────────────────────────


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values (family-wise error control).

    Args:
        pvalues: Raw p-values.

    Returns:
        Adjusted p-values in the input order; reject where adjusted <= alpha.

    Report:
        Five headline tests are run, so the chance of at least one false
        positive at 5% each would be about 23% uncorrected. Holm keeps it at 5%.
    """
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


# ── resampling ───────────────────────────────────────────────────────────────


def bootstrap_indices_ci(
    n: int,
    statistic: Callable[[IntArray], float],
    *,
    seed: int,
    n_boot: int = 2000,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Percentile bootstrap interval for any statistic of resampled row indices.

    Resampling indices (not values) keeps paired data paired.

    Args:
        n: Number of rows.
        statistic: Maps an index array (length n, with repeats) to a number.
            Non-finite values are dropped.
        seed: Seed for the resampling generator.
        n_boot: Bootstrap replicates.
        alpha: Two-sided error rate.

    Returns:
        (low, high) percentiles; (nan, nan) if n is 0 or no replicate is finite.
    """
    if n == 0:
        return float("nan"), float("nan")
    g = np.random.default_rng(seed)
    idx = g.integers(0, n, size=(n_boot, n))
    reps = np.array([statistic(row) for row in idx], dtype=np.float64)
    reps = reps[np.isfinite(reps)]
    if reps.size == 0:
        return float("nan"), float("nan")
    lo, hi = np.quantile(reps, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)


def bootstrap_ci(
    values: Sequence[float],
    *,
    seed: int,
    n_boot: int = 2000,
    alpha: float = 0.05,
    stat: Callable[[FloatArray], float] | None = None,
) -> tuple[float, float]:
    """Percentile bootstrap interval for a statistic of one sample (default: the mean).

    Args:
        values: The sample.
        seed: Seed for the resampling generator.
        n_boot: Bootstrap replicates.
        alpha: Two-sided error rate.
        stat: Statistic of a 1-D array; the mean when omitted.

    Returns:
        (low, high).
    """
    x = _as_float(values)
    f: Callable[[FloatArray], float] = stat or (lambda a: float(np.mean(a)))
    return bootstrap_indices_ci(len(x), lambda i: f(x[i]), seed=seed, n_boot=n_boot, alpha=alpha)


def permutation_pvalue(observed: float, null_stats: Sequence[float]) -> float:
    """Add-one permutation p-value, P(null >= observed); never exactly 0.

    Args:
        observed: The statistic on the real data.
        null_stats: The statistic on each permuted data set.

    Returns:
        (count(null >= observed) + 1) / (len(null) + 1).
    """
    eps = 1e-12  # treat float ties as ties
    count = sum(1 for s in null_stats if s >= observed - eps)
    return (count + 1) / (len(null_stats) + 1)
