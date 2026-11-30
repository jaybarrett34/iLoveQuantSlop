"""ilqs.eval.stats against independent references: SciPy, statsmodels, scikit-learn, hand values."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
import pytest
from scipy import stats as sps
from sklearn.metrics import cohen_kappa_score
from statsmodels.stats.contingency_tables import mcnemar
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

from ilqs.eval import stats

Seeded = Callable[[str], np.random.Generator]
COUNTS = [(0, 10), (3, 10), (1, 1), (50, 100), (97, 100), (212, 400)]


def test_norm_ppf_matches_scipy() -> None:
    # Acklam's approximation is accurate to about 1.15e-9 absolute.
    for p in (1e-6, 0.01, 0.02425, 0.2, 0.5, 0.8, 0.975, 0.999999):
        assert stats.norm_ppf(p) == pytest.approx(sps.norm.ppf(p), abs=1e-8)


def test_wilson_interval_matches_statsmodels() -> None:
    for k, n in COUNTS:
        lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
        assert stats.wilson_interval(k, n) == pytest.approx((lo, hi), abs=1e-9)


def test_binomial_test_matches_scipy_one_sided() -> None:
    for k, n, p0 in [(7, 10, 0.5), (0, 10, 0.5), (60, 100, 0.5), (15, 60, 1 / 6), (300, 300, 0.5)]:
        ref = sps.binomtest(k, n, p0, alternative="greater").pvalue
        assert stats.binomial_test(k, n, p0) == pytest.approx(ref, rel=1e-9, abs=1e-300)


def test_mcnemar_exact_matches_statsmodels_and_binomtest() -> None:
    for b, c in [(0, 5), (3, 9), (10, 10), (1, 30), (25, 12)]:
        table = [[40, b], [c, 40]]
        ref = mcnemar(table, exact=True).pvalue
        assert stats.mcnemar_exact(b, c) == pytest.approx(ref, rel=1e-9)
        on_discordant = sps.binomtest(b, b + c, 0.5, alternative="two-sided").pvalue
        assert stats.mcnemar_exact(b, c) == pytest.approx(on_discordant, rel=1e-9)


def test_mcnemar_without_discordant_pairs_is_one() -> None:
    assert stats.mcnemar_exact(0, 0) == 1.0


def test_two_proportion_ztest_matches_statsmodels() -> None:
    z, p = stats.two_proportion_ztest(60, 100, 40, 100)
    ref_z, ref_p = proportions_ztest([60, 40], [100, 100], alternative="larger")
    assert (z, p) == pytest.approx((ref_z, ref_p), rel=1e-9)


def test_brier_hand_worked() -> None:
    # (0.9-1)^2 + (0.6-0)^2 + (0.2-0)^2 = 0.01 + 0.36 + 0.04 = 0.41, over 3.
    assert stats.brier([0.9, 0.6, 0.2], [1, 0, 0]) == pytest.approx(0.41 / 3, abs=1e-12)


def test_ece_hand_worked() -> None:
    # 5 bins of width 0.2. Bin [0, 0.2]: conf 0.125, hit 0.5, weight 2/5 -> 0.15.
    # Bin (0.6, 0.8]: conf 0.725, hit 0.5, weight 2/5 -> 0.09.
    # Bin (0.8, 1]: conf 0.9, hit 1.0, weight 1/5 -> 0.02. Total 0.26.
    bins = stats.reliability_bins([0.1, 0.15, 0.7, 0.75, 0.9], [0, 1, 1, 0, 1], n_bins=5)
    assert [b.count for b in bins] == [2, 0, 0, 2, 1]
    assert stats.ece(bins) == pytest.approx(0.26, abs=1e-12)


def test_reliability_bins_are_right_closed() -> None:
    # 0.2 sits on the first edge; right-closed bins (as in scikit-learn) put it in bin 0.
    bins = stats.reliability_bins([0.2, 0.2000001], [1, 0], n_bins=5)
    assert [b.count for b in bins[:2]] == [1, 1]


def test_overconfidence_gap_hand_worked() -> None:
    # Mean confidence 0.8, hit rate 0.5.
    assert stats.overconfidence_gap([0.8, 0.8, 0.8, 0.8], [1, 0, 1, 0]) == pytest.approx(0.3)


def test_calibration_in_the_large_hand_worked() -> None:
    # Four 50% calls, all hit: expected 2, observed 4, variance 1, z = -2.
    z, p = stats.calibration_in_the_large([0.5] * 4, [1, 1, 1, 1])
    assert z == pytest.approx(-2.0)
    assert p == pytest.approx(2 * sps.norm.sf(2.0), rel=1e-9)


def test_entropy_matches_scipy() -> None:
    labels = ["up"] * 5 + ["down"] * 3 + ["flat"] * 2
    assert stats.entropy(labels) == pytest.approx(sps.entropy([5, 3, 2], base=2), rel=1e-12)
    assert stats.entropy(["up"] * 4) == 0.0


def test_majority_share_hand_worked() -> None:
    assert stats.majority_share(["up", "up", "down", "flat"]) == 0.5


def test_weighted_kappa_matches_sklearn(seeded: Seeded) -> None:
    for name in ("kappa-a", "kappa-b", "kappa-c"):
        g = seeded(name)
        a = g.integers(1, 6, size=40)
        b = np.clip(a + g.integers(-1, 2, size=40), 1, 5)
        ref = cohen_kappa_score(a, b, weights="quadratic", labels=[1, 2, 3, 4, 5])
        assert stats.cohen_kappa_weighted(a.tolist(), b.tolist()) == pytest.approx(ref, abs=1e-12)


def test_weighted_kappa_undefined_for_one_shared_category() -> None:
    assert math.isnan(stats.cohen_kappa_weighted([3, 3, 3], [3, 3, 3]))


@pytest.mark.parametrize(
    "pvalues",
    [[0.01, 0.04, 0.03, 0.2, 0.5], [0.02, 0.02, 0.9], [0.4, 0.3, 0.6, 0.8, 0.9]],
)
def test_holm_matches_statsmodels(pvalues: list[float]) -> None:
    ref = multipletests(pvalues, method="holm")[1]
    assert stats.holm(pvalues) == pytest.approx(list(ref), abs=1e-12)


def test_permutation_pvalue_add_one() -> None:
    # Two of four null values reach 3: (2 + 1) / (4 + 1).
    assert stats.permutation_pvalue(3.0, [1.0, 2.0, 3.0, 4.0]) == pytest.approx(0.6)
    assert stats.permutation_pvalue(99.0, [1.0, 2.0]) == pytest.approx(1 / 3)


def test_bootstrap_ci_brackets_mean_and_narrows_with_n(seeded: Seeded) -> None:
    for name in ("boot-a", "boot-b", "boot-c"):
        g = seeded(name)
        small, large = g.normal(0, 1, 30), g.normal(0, 1, 480)
        lo_s, hi_s = stats.bootstrap_ci(small.tolist(), seed=1, n_boot=1000)
        lo_l, hi_l = stats.bootstrap_ci(large.tolist(), seed=1, n_boot=1000)
        assert lo_s <= small.mean() <= hi_s
        assert lo_l <= large.mean() <= hi_l
        # Width scales as 1/sqrt(n): 16x the data is about 4x narrower; require 2x.
        assert (hi_l - lo_l) < (hi_s - lo_s) / 2


def test_bootstrap_percentiles_sit_at_alpha_over_two() -> None:
    # Statistic = the first resampled index, uniform on 0..99, so the 2.5th and 97.5th
    # percentiles of the replicates are about 2.5 and 97. With 20 000 replicates the SE
    # of each sample quantile is sqrt(0.025 * 0.975 / 20 000) * 100 = 0.11 index units;
    # +-1 unit is about 9 SE. A 5 % / 95 % slip would land near 5 and 94.
    lo, hi = stats.bootstrap_indices_ci(100, lambda i: float(i[0]), seed=11, n_boot=20_000)
    assert 1.5 <= lo <= 3.5
    assert 96.0 <= hi <= 98.0


def test_bootstrap_is_reproducible_for_a_seed(seeded: Seeded) -> None:
    x = seeded("boot-repro").normal(0, 1, 60).tolist()
    assert stats.bootstrap_ci(x, seed=5, n_boot=300) == stats.bootstrap_ci(x, seed=5, n_boot=300)


def test_bootstrap_of_nothing_is_nan() -> None:
    assert all(math.isnan(v) for v in stats.bootstrap_indices_ci(0, lambda i: 0.0, seed=1))
    assert all(math.isnan(v) for v in stats.bootstrap_indices_ci(5, lambda i: float("nan"), seed=1))


def test_weighted_kappa_rejects_misaligned_or_empty_ratings() -> None:
    with pytest.raises(ValueError, match="aligned"):
        stats.cohen_kappa_weighted([1, 2], [1])
    with pytest.raises(ValueError, match="at least one"):
        stats.cohen_kappa_weighted([], [])


def test_bootstrap_indices_keep_pairs_paired(seeded: Seeded) -> None:
    x = seeded("paired").normal(0, 5, 50)
    y = x - 1.0  # every pair differs by exactly 1
    lo, hi = stats.bootstrap_indices_ci(50, lambda i: float(np.mean(x[i] - y[i])), seed=3)
    assert (lo, hi) == pytest.approx((1.0, 1.0), abs=1e-9)
