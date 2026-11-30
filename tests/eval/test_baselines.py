"""Baselines: walk-forward folds, gradient boosting on noise and on signal, persistence rule."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from ilqs.core.models import Bar, Window
from ilqs.eval.baselines import (
    leakage_violations,
    persistence_vol_baseline,
    walk_forward_classifier,
    walk_forward_splits,
)
from ilqs.eval.config import GBMSpec

T0 = datetime(2025, 3, 3, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _one_thread() -> object:
    """Gradient boosting on one OpenMP thread: fast and stable on a busy machine."""
    with threadpool_limits(1):
        yield


SPEC = GBMSpec(n_splits=4, max_iter=30, max_depth=3)


def _ends(n: int) -> list[datetime]:
    return [T0 + timedelta(minutes=10 * i) for i in range(n)]


def null_auc_se(y: np.ndarray) -> float:
    """Standard error of AUC under H0 (Mann-Whitney): sqrt((n1 + n0 + 1) / (12 n1 n0))."""
    n1 = float(y.sum())
    n0 = float(len(y) - n1)
    return math.sqrt((n1 + n0 + 1) / (12 * n1 * n0))


def test_walk_forward_folds_are_purged_and_forward_only() -> None:
    ends = _ends(200)
    folds = walk_forward_splits(ends, horizon_minutes=30, n_splits=4)
    assert len(folds) == 4
    assert leakage_violations(folds, ends, 30) == []
    for f in folds:
        assert max(f.train) < min(f.test)
        # Horizon 30 min, windows 10 min apart: the last 3 rows before the test block are purged.
        assert min(f.test) - max(f.train) == 4


def test_gbm_on_noise_has_out_of_sample_auc_near_half(
    seeded: Callable[[str], np.random.Generator],
) -> None:
    for name in ("noise-a", "noise-b", "noise-c"):
        g = seeded(name)
        x = g.normal(size=(300, 6))
        y = (g.random(300) < 0.5).astype(float)
        rep, _ = walk_forward_classifier(
            x, y, _ends(300), horizon_minutes=15, spec=SPEC, seed=1, target="noise"
        )
        assert rep.auc_out_pooled is not None
        tested_y = y[60:]  # 4 test blocks of 60 rows after the first block
        # 4 null standard errors: a false failure has probability below 1e-4 per seed.
        assert abs(rep.auc_out_pooled - 0.5) < 4 * null_auc_se(tested_y)
        # The model has capacity: it fits noise in sample.
        assert rep.auc_in_mean is not None
        assert rep.auc_in_mean > 0.7


def test_gbm_finds_real_signal_out_of_sample(seeded: Callable[[str], np.random.Generator]) -> None:
    g = seeded("signal")
    x = g.normal(size=(300, 6))
    y = (x[:, 0] + 0.3 * g.normal(size=300) > 0).astype(float)
    rep, oos = walk_forward_classifier(
        x, y, _ends(300), horizon_minutes=15, spec=SPEC, seed=1, target="signal"
    )
    assert rep.auc_out_pooled is not None
    assert rep.auc_out_pooled > 0.85
    assert rep.shuffled_auc_out_pooled is not None
    assert rep.shuffled_auc_out_pooled < 0.65
    assert np.isnan(oos[:60]).all()  # the first block is never tested


def test_persistence_rule_ignores_later_windows(bars_factory: Callable[..., list[Bar]]) -> None:
    def win(i: int, seed: str) -> Window:
        bars = bars_factory(seed_name=seed, n=90, start=T0 + timedelta(days=i))
        return Window(window_id=f"w{i}", end=bars[-1].ts, bars=tuple(bars))

    early = [win(i, f"p{i}") for i in range(6)]
    later = [win(6, "calm"), win(7, "wild")]
    a = persistence_vol_baseline(early + later)
    b = persistence_vol_baseline([*early, win(6, "other"), win(7, "other2")])
    assert {k: a[k] for k in ("w1", "w2", "w3", "w4", "w5")} == {
        k: b[k] for k in ("w1", "w2", "w3", "w4", "w5")
    }
    assert "w0" not in a  # nothing earlier to compare against
