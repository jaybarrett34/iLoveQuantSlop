"""Windows never show a bar after ``end``; labels come only from bars after ``end``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from ilqs.core.models import Direction
from ilqs.data.frame import BarFrame, datetime_to_ns, ns_to_datetime
from ilqs.data.sessions import NS_PER_MIN, Session
from ilqs.data.windows import Labeler, WindowSampler, split_of, time_bucket

FrameFactory = Callable[..., BarFrame]
N = 3 * 1440
PROPERTY = {"deadline": None, "database": None}


def _with_future(frame: BarFrame, i: int, shift_points: float) -> BarFrame:
    """Copy of ``frame`` with every bar after ``i`` shifted by ``shift_points``."""
    cols = [a.copy() for a in (frame.o, frame.h, frame.l, frame.c)]
    for a in cols:
        a[i + 1 :] += shift_points
    return BarFrame(frame.ts.copy(), *cols, frame.v.copy())


@settings(max_examples=60, **PROPERTY)
@given(i_frac=st.floats(0.0, 1.0), lookback=st.integers(1, 200))
def test_window_bars_never_extend_past_end(
    frame_factory: FrameFactory, i_frac: float, lookback: int
) -> None:
    frame = frame_factory(seed_name="win", n=N)
    i = int(i_frac * (len(frame) - 1))
    w = WindowSampler(frame, lookback=lookback).window_at(i)
    assert w.bars[-1].ts == w.end
    assert all(b.ts <= w.end for b in w.bars)
    assert len(w.bars) == min(lookback, i + 1)


@settings(max_examples=30, **PROPERTY)
@given(i_frac=st.floats(0.05, 0.9), shift=st.floats(-500.0, 500.0).filter(lambda x: abs(x) > 1))
def test_changing_later_bars_changes_the_label_but_not_the_window(
    frame_factory: FrameFactory, i_frac: float, shift: float
) -> None:
    frame = frame_factory(seed_name="win", n=N)
    i = int(i_frac * (len(frame) - 1))
    base = WindowSampler(frame, lookback=60)
    moved = WindowSampler(_with_future(frame, i, shift), lookback=60)
    assert base.window_at(i) == moved.window_at(i)
    delta = moved.label_at(i).move_points - base.label_at(i).move_points
    assert abs(delta - shift) < 1e-6


def test_label_direction_must_beat_the_round_turn_cost() -> None:
    lab = Labeler()
    cost = lab.cost_points  # 2.77 ticks * 0.25 = 0.6925 points
    assert abs(cost - 0.6925) < 1e-12
    assert lab.direction(0.75) is Direction.UP
    assert lab.direction(0.5) is Direction.FLAT
    assert lab.direction(-0.75) is Direction.DOWN
    # A move of exactly the cost does not beat it.
    assert lab.direction(cost) is Direction.FLAT
    assert lab.direction(-cost) is Direction.FLAT


def _geometric(n: int, step: float, gap_at: int | None = None) -> BarFrame:
    """Closes 100 * exp(step * k): every 1-minute log return is exactly ``step``."""
    c = 100.0 * np.exp(step * np.arange(n))
    minutes = np.arange(n, dtype=np.int64)
    if gap_at is not None:
        minutes[gap_at:] += 5
    ts = datetime_to_ns(ns_to_datetime(0)) + minutes * NS_PER_MIN
    return BarFrame(ts, c.copy(), c + 0.25, c - 0.25, c.copy(), np.ones(n))


def test_realized_vol_is_root_sum_of_squared_log_returns_over_the_next_hour() -> None:
    # 60 returns of 0.01 each: sqrt(60 * 1e-4) = sqrt(0.006).
    frame = _geometric(100, 0.01)
    vol = Labeler(vol_minutes=60).realized_vol(frame, 10)
    assert vol is not None
    assert abs(vol - np.sqrt(0.006)) < 1e-12


def test_realized_vol_is_unknown_without_a_full_gap_free_hour() -> None:
    lab = Labeler(vol_minutes=60)
    assert lab.realized_vol(_geometric(100, 0.01), 40) is None  # bar 100 does not exist
    assert lab.realized_vol(_geometric(100, 0.01), 39) is not None  # bar 99 is the last
    assert lab.realized_vol(_geometric(100, 0.01, gap_at=30), 10) is None  # 5-minute hole


def test_label_move_is_close_at_horizon_minus_close_at_end() -> None:
    frame = _geometric(100, 0.01)
    lab = Labeler(horizon_minutes=15).label(frame, 20, "w")
    assert abs(lab.move_points - (frame.c[35] - frame.c[20])) < 1e-12
    assert lab.horizon_minutes == 15


def test_sampled_windows_are_rth_and_labels_align(frame_factory: FrameFactory) -> None:
    frame = frame_factory(seed_name="sample", n=5 * 1440)
    sampler = WindowSampler(frame, lookback=30)
    ws = sampler.sample(n=40, seed=7)
    assert len(ws.windows) == len(ws.labels) == 40
    assert [w.window_id for w in ws.windows] == [lab.window_id for lab in ws.labels]
    minutes = frame.calendar.minute_of_day[sampler.sample_indices(40, 7)]
    assert np.all((minutes >= 8 * 60 + 30) & (minutes < 15 * 60 - 30))  # horizon fits in RTH


def test_sample_is_reproducible_for_a_seed_and_differs_across_seeds(
    frame_factory: FrameFactory,
) -> None:
    sampler = WindowSampler(frame_factory(seed_name="sample", n=5 * 1440), lookback=30)
    a = sampler.sample_indices(30, seed=1)
    assert np.array_equal(a, sampler.sample_indices(30, seed=1))
    assert not np.array_equal(a, sampler.sample_indices(30, seed=2))


def test_sample_takes_an_equal_quota_from_every_stratum(frame_factory: FrameFactory) -> None:
    sampler = WindowSampler(frame_factory(seed_name="sample", n=5 * 1440), lookback=30)
    cand = sampler.candidates()
    key_of = dict(zip(cand.tolist(), sampler.strata(cand), strict=True))
    # One year x 3 time buckets x 3 terciles = 9 strata, each far larger than 10.
    assert len(set(key_of.values())) == 9
    idx = sampler.sample_indices(90, seed=3)
    counts: dict[tuple[int, int, int], int] = {}
    for i in idx.tolist():
        counts[key_of[i]] = counts.get(key_of[i], 0) + 1
    assert sorted(counts.values()) == [10] * 9
    # 10 over 9 strata: the first stratum in sorted order takes the one extra.
    idx10 = sampler.sample_indices(10, seed=3)
    first = min(key_of.values())
    assert sum(key_of[i] == first for i in idx10.tolist()) == 2
    assert np.all(np.diff(idx10) > 0)  # sorted by time, no repeats


def test_candidates_are_exactly_the_bars_with_history_and_a_clean_rth_horizon(
    frame_factory: FrameFactory,
) -> None:
    # Start at 08:00 CT so the first RTH bar is bar 30 and both warmups bind on day one.
    frame = frame_factory(
        seed_name="cand", n=2 * 1440, start=datetime(2025, 3, 10, 13, 0, tzinfo=UTC)
    )
    stamps = [ns_to_datetime(int(t)) for t in frame.ts]
    horizon = 15
    # (lookback, vol_lookback): history-bound first, then volatility-bound.
    for lookback, vol_lb in ((90, 45), (30, 75)):
        sampler = WindowSampler(
            frame, lookback=lookback, labeler=Labeler(horizon_minutes=horizon), vol_lookback=vol_lb
        )
        # Independent restatement with the scalar session rules (tested in test_sessions.py).
        expected = [
            i
            for i in range(len(frame) - horizon)
            if i >= max(lookback - 1, vol_lb)
            and Session.is_rth(stamps[i])
            and Session.is_rth(stamps[i + horizon])
            and Session.trading_day(stamps[i]) == Session.trading_day(stamps[i + horizon])
            and frame.ts[i + horizon] - frame.ts[i] == horizon * NS_PER_MIN
        ]
        assert expected[0] == max(lookback - 1, vol_lb)  # the warmup is what binds
        assert sampler.candidates().tolist() == expected


def test_asking_for_more_windows_than_exist_returns_each_candidate_once(
    frame_factory: FrameFactory,
) -> None:
    sampler = WindowSampler(frame_factory(seed_name="sample", n=5 * 1440), lookback=30)
    assert sampler.sample_indices(10**6, seed=1).tolist() == sampler.candidates().tolist()


def test_strata_time_bucket_agrees_with_time_bucket(frame_factory: FrameFactory) -> None:
    sampler = WindowSampler(frame_factory(seed_name="sample", n=5 * 1440), lookback=30)
    cand = sampler.candidates()
    minutes = sampler.frame.calendar.minute_of_day[cand].tolist()
    assert 600 in minutes  # the 10:00 CT edge is among the candidates
    buckets = [b for _, b, _ in sampler.strata(cand)]
    assert buckets == [time_bucket(m) for m in minutes]


def test_trailing_vol_uses_only_the_last_k_returns(frame_factory: FrameFactory) -> None:
    frame = frame_factory(seed_name="tvol", n=600)
    k = 20
    sampler = WindowSampler(frame, lookback=10, vol_lookback=k)
    r = np.diff(np.log(frame.c))  # r[j - 1] is the return into bar j
    got = sampler.trailing_vol()
    assert np.isnan(got[:k]).all()
    for i in (k, k + 1, 333, len(frame) - 1):
        assert abs(got[i] - np.sqrt(np.sum(r[i - k : i] ** 2))) < 1e-9


def test_time_bucket_edges_are_left_closed() -> None:
    # 08:30 open, 10:00 midday, 13:00 close bucket, 15:00 end of RTH (CT minutes).
    edges = [(509, -1), (510, 0), (599, 0), (600, 1), (779, 1), (780, 2), (899, 2), (900, -1)]
    assert [time_bucket(m) for m, _ in edges] == [b for _, b in edges]


def test_splits_follow_the_study_design() -> None:
    assert split_of(date(2024, 12, 31)) == "dev"
    assert split_of(date(2025, 1, 2)) == "holdout"
    assert split_of(date(2025, 12, 31)) == "holdout"
    assert split_of(date(2026, 1, 1)) == "post_cutoff"
    assert split_of(date(2026, 8, 3)) == "post_cutoff"
