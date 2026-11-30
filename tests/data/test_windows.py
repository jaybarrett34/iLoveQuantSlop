"""Windows never show a bar after ``end``; labels come only from bars after ``end``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from ilqs.core.models import Direction
from ilqs.data.frame import BarFrame
from ilqs.data.windows import Labeler, WindowSampler, split_of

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


def test_sample_spreads_across_time_of_day_and_volatility(frame_factory: FrameFactory) -> None:
    sampler = WindowSampler(frame_factory(seed_name="sample", n=5 * 1440), lookback=30)
    idx = sampler.sample_indices(90, seed=3)
    strata = sampler.strata(idx)
    # One year x 3 time buckets x 3 terciles = 9 strata, 10 windows each.
    counts = {k: strata.count(k) for k in set(strata)}
    assert len(counts) == 9


def test_splits_follow_the_study_design() -> None:
    assert split_of(date(2024, 12, 31)) == "dev"
    assert split_of(date(2025, 1, 2)) == "holdout"
    assert split_of(date(2026, 8, 3)) == "post_cutoff"
