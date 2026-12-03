"""Forming-bar ticks: the polling feed keeps the open bar, the hub broadcasts it (streams.py)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from ilqs.api.streams import MarketHub
from ilqs.broker.market_stream import PollingBarFeed
from ilqs.core.models import Bar

T0 = datetime(2026, 12, 2, 15, 0, tzinfo=UTC)


def bar(minute: int, c: float) -> Bar:
    return Bar(ts=T0 + timedelta(minutes=minute), o=c, h=c, l=c, c=c, v=1)


def test_polling_feed_keeps_the_open_bar_as_forming():
    now = T0 + timedelta(minutes=2, seconds=20)
    feed = PollingBarFeed(
        lambda s, e: [bar(0, 1.0), bar(1, 2.0), bar(2, 3.0)],
        clock=lambda: now,
        max_polls=1,
        sleep=lambda s: asyncio.sleep(0),
    )

    async def run() -> list[Bar]:
        return [b async for b in feed.stream()]

    closed = asyncio.run(run())
    assert [b.c for b in closed] == [1.0, 2.0]
    forming = feed.forming()
    assert forming is not None
    assert forming.c == 3.0


def test_hub_broadcasts_each_new_forming_bar_once():
    class Feed:
        name = "test"
        current = bar(0, 1.0)

        def history(self, minutes: int = 60) -> list[Bar]:
            return []

        def forming(self) -> Bar:
            return self.current

        async def stream(self):
            await asyncio.sleep(0.05)
            self.current = bar(0, 2.0)
            await asyncio.sleep(0.05)
            return
            yield  # pragma: no cover

    ticks: list[float] = []

    async def run() -> list[dict]:
        hub = MarketHub(Feed(), lambda b: [], lambda b: ticks.append(b.c), tick_interval=0.01)
        q = hub.subscribe()
        out = []
        while (m := await q.get()) is not None:
            out.append(m)
        return out

    msgs = asyncio.run(run())
    assert [m["bar"]["c"] for m in msgs if m["type"] == "tick"] == [1.0, 2.0]
    assert ticks == [1.0, 2.0]
