"""Resampling 1-minute bars into N-minute bars anchored at 08:30 CT."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import numpy as np

from ilqs.core.models import Bar
from ilqs.data.frame import BarFrame, datetime_to_ns
from ilqs.data.resample import Resampler, resample

FrameFactory = Callable[..., BarFrame]


def test_five_minute_bars_start_on_the_rth_open_grid(frame_factory: FrameFactory) -> None:
    # Start at 08:28 CT so the first bucket is the partial 08:25 bar.
    start = datetime(2025, 3, 10, 13, 28, tzinfo=UTC)
    out = Resampler(5).resample(frame_factory(seed_name="grid", n=60, start=start))
    first_two = [
        datetime(2025, 3, 10, 13, 25, tzinfo=UTC),
        datetime(2025, 3, 10, 13, 30, tzinfo=UTC),
    ]
    assert out.frame.ts[:2].tolist() == [datetime_to_ns(t) for t in first_two]
    assert np.all(np.diff(out.frame.ts) == 5 * 60_000_000_000)
    assert out.last_index[:2].tolist() == [1, 6]  # 08:28..08:29, then 08:30..08:34


def test_aggregation_takes_first_open_last_close_extremes_and_summed_volume(
    bars_factory: Callable[..., list[Bar]],
) -> None:
    one = bars_factory(seed_name="agg", n=10)  # starts 08:30 CT
    five = resample(one, 5)
    assert len(five) == 2
    chunk = one[5:10]
    bar = five[1]
    assert bar.ts == chunk[0].ts
    assert (bar.o, bar.c) == (chunk[0].o, chunk[-1].c)
    assert bar.h == max(b.h for b in chunk)
    assert bar.l == min(b.l for b in chunk)
    assert bar.v == sum(b.v for b in chunk)


def test_missing_minutes_do_not_merge_neighbouring_buckets(
    bars_factory: Callable[..., list[Bar]],
) -> None:
    one = bars_factory(seed_name="gap", n=15)
    holed = one[:3] + one[10:]  # 08:33 .. 08:39 missing: the 08:35 bucket is empty
    five = resample(holed, 5)
    assert [b.ts for b in five] == [one[0].ts, one[10].ts]
    assert five[0].c == one[2].c
