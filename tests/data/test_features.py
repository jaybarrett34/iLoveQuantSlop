"""Backward-only features: values at t never depend on bars after t."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import numpy as np
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ilqs.core.seeds import rng
from ilqs.data.features import FEATURE_NAMES, FeatureEngine, ema
from ilqs.data.frame import BarFrame, datetime_to_ns
from ilqs.data.sessions import PHASE_RTH

FrameFactory = Callable[..., BarFrame]
ENGINE = FeatureEngine()
# Session-scoped fixtures only; no example database written into the repo.
PROPERTY = {
    "deadline": None,
    "database": None,
    "suppress_health_check": [HealthCheck.function_scoped_fixture],
}


def _alter_after(frame: BarFrame, t: int, seed: int) -> BarFrame:
    """Same bars up to ``t``; bars after ``t`` replaced by an unrelated random walk."""
    g = rng("alter", seed)
    n = len(frame)
    o, h, lo, c, v = (a.copy() for a in (frame.o, frame.h, frame.l, frame.c, frame.v))
    k = n - t - 1
    if k > 0:
        nc = c[t] + np.cumsum(g.normal(0, 25.0, k))
        no = np.concatenate(([c[t]], nc[:-1]))
        o[t + 1 :], c[t + 1 :] = no, nc
        h[t + 1 :] = np.maximum(no, nc) + g.uniform(0, 30, k)
        lo[t + 1 :] = np.minimum(no, nc) - g.uniform(0, 30, k)
        v[t + 1 :] = g.integers(0, 5000, k)
    return BarFrame(frame.ts.copy(), o, h, lo, c, v)


@settings(max_examples=40, **PROPERTY)
@given(t_frac=st.floats(0.0, 1.0), seed=st.integers(0, 10_000), name=st.sampled_from(["a", "b"]))
def test_no_feature_changes_when_later_bars_change(
    frame_factory: FrameFactory, t_frac: float, seed: int, name: str
) -> None:
    frame = frame_factory(seed_name=name, n=3 * 1440)
    t = int(t_frac * (len(frame) - 1))
    base = ENGINE.compute(frame)
    other = ENGINE.compute(_alter_after(frame, t, seed))
    for key in FEATURE_NAMES:
        np.testing.assert_array_equal(base[key][: t + 1], other[key][: t + 1], err_msg=key)


@settings(max_examples=25, **PROPERTY)
@given(t_frac=st.floats(0.0, 1.0))
def test_features_on_a_prefix_equal_features_on_the_full_series(
    frame_factory: FrameFactory, t_frac: float
) -> None:
    frame = frame_factory(seed_name="prefix", n=2 * 1440)
    t = int(t_frac * (len(frame) - 1))
    full = ENGINE.compute(frame)
    part = ENGINE.compute(frame.slice(0, t + 1))
    for key in FEATURE_NAMES:
        np.testing.assert_array_equal(full[key][: t + 1], part[key], err_msg=key)


def test_ema_matches_the_textbook_recursion() -> None:
    x = np.array([10.0, 11.0, 12.0, 11.0, 13.0])
    alpha = 0.5
    # y0 = x0; y_i = a x_i + (1 - a) y_{i-1}: 10, 10.5, 11.25, 11.125, 12.0625
    np.testing.assert_allclose(ema(x, alpha, 0), [10.0, 10.5, 11.25, 11.125, 12.0625])
    assert np.isnan(ema(x, alpha, 2)[:2]).all()


def test_prior_high_is_the_previous_sessions_rth_high(frame_factory: FrameFactory) -> None:
    frame = frame_factory(seed_name="prior", n=3 * 1440)
    feats = ENGINE.compute(frame)
    cal = frame.calendar
    days = np.unique(cal.session_id[cal.phase == PHASE_RTH])
    first, second = days[0], days[1]
    rth_first = (cal.session_id == first) & (cal.phase == PHASE_RTH)
    on_second = np.flatnonzero(cal.session_id == second)
    assert np.all(feats["prior_high"][on_second] == frame.h[rth_first].max())
    assert np.all(feats["prior_low"][on_second] == frame.l[rth_first].min())
    assert np.isnan(feats["prior_high"][cal.session_id == first]).all()


def test_opening_range_is_unknown_until_0845_ct(frame_factory: FrameFactory) -> None:
    frame = frame_factory(seed_name="or", n=1440)
    feats = ENGINE.compute(frame)
    i_0844 = frame.index_at_or_after(datetime_to_ns(datetime(2025, 3, 10, 13, 44, tzinfo=UTC)))
    assert np.isnan(feats["or_high"][i_0844 - 1])  # 08:43 CT bar: range not complete
    or_slice = slice(i_0844 - 14, i_0844 + 1)  # 08:30 .. 08:44 CT
    assert feats["or_high"][i_0844] == frame.h[or_slice].max()
    assert feats["or_low"][i_0844 + 30] == frame.l[or_slice].min()


def test_vwap_restarts_at_the_rth_open(frame_factory: FrameFactory) -> None:
    frame = frame_factory(seed_name="vwap", n=1440)
    feats = ENGINE.compute(frame)
    i_open = frame.index_at_or_after(datetime_to_ns(datetime(2025, 3, 10, 13, 30, tzinfo=UTC)))
    typical = (frame.h[i_open] + frame.l[i_open] + frame.c[i_open]) / 3.0
    assert feats["vwap"][i_open] == typical
    two = slice(i_open, i_open + 2)
    tp = (frame.h[two] + frame.l[two] + frame.c[two]) / 3.0
    expected = float(np.sum(tp * frame.v[two]) / np.sum(frame.v[two]))
    assert abs(feats["vwap"][i_open + 1] - expected) < 1e-9
