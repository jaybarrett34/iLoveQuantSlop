"""Aggregate 1-minute bars into N-minute bars aligned to the 08:30 CT open."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from ilqs.core.models import Bar
from ilqs.data.frame import BarFrame, IntArray
from ilqs.data.sessions import NS_PER_MIN, RTH_OPEN_MIN, Calendar


@dataclass(frozen=True)
class Resampled:
    """N-minute bars plus, for each, the index of its last 1-minute constituent.

    ``last_index[j]`` is the source bar after which bar ``j`` is complete: a
    decision on bar ``j`` may only be acted on from source bar
    ``last_index[j] + 1`` onward.
    """

    frame: BarFrame
    last_index: IntArray


class Resampler:
    """Aggregates bars into ``minutes``-long buckets.

    Buckets are anchored to the RTH open in Central Time, so a 5, 15 or 60
    minute bar always starts at 08:30 CT (and at 08:30 plus multiples of N).
    Aggregation is per bucket, never across a missing bucket, and order
    independent of how many 1-minute bars a bucket actually has.

    Args:
        minutes: Target bar length.

    Report:
        Strategies decide on 5-minute bars built from 1-minute data. Each
        5-minute bar is only "known" once its last minute has closed, which is
        what keeps the backtest free of the classic one-bar lookahead.
    """

    def __init__(self, minutes: int) -> None:
        if minutes < 1:
            raise ValueError("minutes must be >= 1")
        self.minutes = minutes

    def bucket_starts(self, frame: BarFrame, calendar: Calendar | None = None) -> IntArray:
        """Open time (ns) of the bucket each source bar belongs to."""
        cal = calendar if calendar is not None else frame.calendar
        offset = np.mod(cal.minute_of_day - RTH_OPEN_MIN, self.minutes)
        return frame.ts - offset * NS_PER_MIN

    def resample(self, frame: BarFrame) -> Resampled:
        """Aggregate ``frame`` (1-minute bars) into this resampler's bar length."""
        if len(frame) == 0:
            return Resampled(BarFrame.empty(self.minutes), np.zeros(0, dtype=np.int64))
        if self.minutes == frame.minutes:
            return Resampled(frame, np.arange(len(frame), dtype=np.int64))
        keys = self.bucket_starts(frame)
        starts = np.concatenate(([0], np.flatnonzero(np.diff(keys) != 0) + 1)).astype(np.int64)
        last = np.concatenate((starts[1:] - 1, [len(frame) - 1])).astype(np.int64)
        out = BarFrame(
            ts=keys[starts],
            o=frame.o[starts],
            h=np.maximum.reduceat(frame.h, starts),
            l=np.minimum.reduceat(frame.l, starts),
            c=frame.c[last],
            v=np.add.reduceat(frame.v, starts),
            minutes=self.minutes,
        )
        return Resampled(out, last)

    def resample_bars(self, bars: Sequence[Bar]) -> list[Bar]:
        """Convenience wrapper over ``core.models.Bar`` lists."""
        return self.resample(BarFrame.from_bars(bars)).frame.to_bars()


def resample(bars: Sequence[Bar], minutes: int) -> list[Bar]:
    """Aggregate 1-minute ``bars`` into ``minutes``-long bars."""
    return Resampler(minutes).resample_bars(bars)
