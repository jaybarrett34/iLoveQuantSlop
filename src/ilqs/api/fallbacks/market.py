"""Synthetic MNQ bars: a seeded random walk per regular-hours session.

Labeled as synthetic everywhere it is shown. Same day, same bars.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache

import numpy as np

from ilqs.core.models import MNQ, Bar
from ilqs.core.seeds import rng
from ilqs.core.timeutil import CT, to_ct

RTH_OPEN = time(8, 30)
RTH_MINUTES = 390
DEFAULT_LIVE_START = datetime(2025, 3, 14, 14, 30, tzinfo=UTC)  # 09:30 CT


def random_walk_bars(
    g: np.random.Generator, start: datetime, n: int, p0: float, sd: float = 2.5
) -> list[Bar]:
    """``n`` one-minute bars from a driftless random walk on the MNQ tick grid.

    Args:
        g: Seeded generator.
        start: Open time of the first bar, aware UTC.
        n: Number of bars.
        p0: First open.
        sd: Per-minute close-to-close standard deviation in points.

    Returns:
        Consistent OHLC bars.
    """
    out: list[Bar] = []
    p = MNQ.round_to_tick(p0)
    for i in range(n):
        o = p
        c = MNQ.round_to_tick(o + g.normal(0, sd))
        h = MNQ.round_to_tick(max(o, c) + abs(g.normal(0, sd * 0.6)))
        lo = MNQ.round_to_tick(min(o, c) - abs(g.normal(0, sd * 0.6)))
        out.append(Bar(ts=start + timedelta(minutes=i), o=o, h=h, l=lo, c=c, v=float(50 + i % 40)))
        p = c
    return out


def session_open(day: date) -> datetime:
    """08:30 CT on ``day`` as aware UTC."""
    return datetime.combine(day, RTH_OPEN, tzinfo=CT).astimezone(UTC)


@lru_cache(maxsize=256)
def _session(day: date, base: float, sd: float) -> tuple[Bar, ...]:
    if day.weekday() >= 5:
        return ()
    g = rng("synthetic-session", day.isoformat())
    p0 = base + float(g.normal(0, 150))
    return tuple(random_walk_bars(g, session_open(day), RTH_MINUTES, p0, sd))


class SyntheticBarSource:
    """``BarSource`` over seeded regular-hours sessions on weekdays.

    Args:
        base: Typical price level.
        sd: Per-minute volatility in points.
    """

    name = "synthetic"

    def __init__(self, base: float = 20_000.0, sd: float = 2.5) -> None:
        self.base = base
        self.sd = sd

    def session(self, day: date) -> list[Bar]:
        """All regular-hours bars of one CT trading day (empty at weekends)."""
        return list(_session(day, self.base, self.sd))

    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        """Bars with ``start <= ts < end``."""
        out: list[Bar] = []
        day = to_ct(start).date()
        while day <= to_ct(end).date():
            out.extend(b for b in self.session(day) if start <= b.ts < end)
            day += timedelta(days=1)
        return out


class SyntheticMarketFeed:
    """Replays synthetic sessions as if live, one bar per ``interval`` seconds.

    Regular hours only: after 15:00 CT it continues at the next weekday's
    08:30 CT, so the desk clock never sits in the closed gap.

    Args:
        source: Bar source.
        start: Market time of the first streamed bar.
        interval: Seconds between bars.
        sleep: Async sleep, injectable.
        max_bars: Stop after this many bars (None runs forever).
    """

    name = "synthetic"

    def __init__(
        self,
        source: SyntheticBarSource,
        start: datetime = DEFAULT_LIVE_START,
        interval: float = 1.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_bars: int | None = None,
    ) -> None:
        self.source = source
        self.start = start
        self.interval = interval
        self.sleep = sleep
        self.max_bars = max_bars

    def history(self, minutes: int = 60) -> list[Bar]:
        """Bars in the ``minutes`` before the stream starts."""
        return self.source.bars(self.start - timedelta(minutes=minutes), self.start)

    def _bars_from_start(self) -> Iterator[Bar]:
        day = to_ct(self.start).date()
        while True:
            yield from (b for b in self.source.session(day) if b.ts >= self.start)
            day += timedelta(days=1)

    async def stream(self) -> AsyncIterator[Bar]:
        """Yield bars forever, or ``max_bars`` of them."""
        for i, bar in enumerate(self._bars_from_start()):
            if self.max_bars is not None and i >= self.max_bars:
                return
            yield bar
            await self.sleep(self.interval)
