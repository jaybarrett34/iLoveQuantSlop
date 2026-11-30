"""BarFrame conversions keep every field and the UTC timestamps."""

from __future__ import annotations

from collections.abc import Callable

from ilqs.core.models import Bar
from ilqs.data.frame import BarFrame


def test_bars_round_trip_through_frame_and_polars(bars_factory: Callable[..., list[Bar]]) -> None:
    bars = bars_factory(seed_name="frame", n=50)
    frame = BarFrame.from_bars(bars)
    assert frame.to_bars() == bars
    assert BarFrame.from_polars(frame.to_polars()).to_bars() == bars


def test_slice_keeps_the_matching_calendar(bars_factory: Callable[..., list[Bar]]) -> None:
    frame = BarFrame.from_bars(bars_factory(seed_name="frame", n=50))
    _ = frame.calendar
    part = frame.slice(10, 20)
    assert part.to_bars() == frame.to_bars(10, 20)
    assert part.calendar.minute_of_day.tolist() == frame.calendar.minute_of_day[10:20].tolist()
