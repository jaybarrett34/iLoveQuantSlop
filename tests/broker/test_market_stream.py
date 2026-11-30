"""Live bar feeds (src/ilqs/broker/market_stream.py) without SignalR or the network."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from ilqs.broker.market_stream import MinuteBarAggregator, PollingBarFeed, make_market_feed
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import Bar

T0 = datetime(2025, 3, 14, 14, 30, tzinfo=UTC)


def bar(minute: int, c: float = 100.0) -> Bar:
    return Bar(ts=T0 + timedelta(minutes=minute), o=c, h=c + 1, l=c - 1, c=c)


async def no_sleep(_: float) -> None:
    return None


def collect(feed: PollingBarFeed) -> list[Bar]:
    async def run() -> list[Bar]:
        return [b async for b in feed.stream()]

    return asyncio.run(run())


def test_polling_emits_each_closed_bar_once():
    now = iter([T0 + timedelta(minutes=2, seconds=5), T0 + timedelta(minutes=3, seconds=1)])
    polls = [[bar(0), bar(1), bar(2)], [bar(1), bar(2), bar(3)]]
    feed = PollingBarFeed(
        lambda s, e: polls.pop(0), clock=lambda: next(now), sleep=no_sleep, max_polls=2
    )
    # poll 1 at 14:32:05: bar 2 is still forming; poll 2 at 14:33:01: bar 2 closed, bar 3 forming
    assert [b.ts.minute for b in collect(feed)] == [30, 31, 32]


def test_failed_poll_is_logged_and_reconnect_fires_once():
    reconnects: list[int] = []
    results: list[object] = [
        IlqsError(ErrorCode.E_BROKER_DISCONNECTED, "down"),
        IlqsError(ErrorCode.E_BROKER_DISCONNECTED, "down"),
        [bar(0)],
        [bar(0)],
    ]

    def fetch(start: datetime, end: datetime) -> list[Bar]:
        r = results.pop(0)
        if isinstance(r, Exception):
            raise r
        return r  # type: ignore[return-value]

    feed = PollingBarFeed(
        fetch,
        clock=lambda: T0 + timedelta(minutes=5),
        sleep=no_sleep,
        max_polls=4,
        on_reconnect=lambda: reconnects.append(1),
    )
    assert [b.ts for b in collect(feed)] == [T0]
    assert reconnects == [1]


def test_history_excludes_the_forming_bar():
    feed = PollingBarFeed(lambda s, e: [bar(0), bar(1)], clock=lambda: T0 + timedelta(seconds=90))
    assert [b.ts for b in feed.history(5)] == [T0]


def test_aggregator_closes_a_bar_when_the_next_minute_prints():
    agg = MinuteBarAggregator()
    assert agg.on_trade(T0 + timedelta(seconds=1), 100.0, 1) is None
    assert agg.on_trade(T0 + timedelta(seconds=30), 103.0, 2) is None
    assert agg.on_trade(T0 + timedelta(seconds=59), 99.0, 1) is None
    done = agg.on_trade(T0 + timedelta(minutes=1, seconds=2), 101.0, 1)
    assert done is not None
    assert (done.ts, done.o, done.h, done.l, done.c, done.v) == (T0, 100.0, 103.0, 99.0, 99.0, 4.0)


def test_aggregator_drops_late_prints_for_a_closed_minute():
    agg = MinuteBarAggregator()
    agg.on_trade(T0 + timedelta(minutes=1), 100.0, 1)
    assert agg.on_trade(T0 + timedelta(seconds=10), 50.0, 1) is None
    cur = agg.current()
    assert cur is not None
    assert cur.l == 100.0


def test_factory_falls_back_to_polling_without_signalr():
    feed = make_market_feed(lambda: "tok", lambda s, e: [], "C", prefer_signalr=False)
    assert feed.name == "polling"
