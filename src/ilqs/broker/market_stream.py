"""Live 1-minute bars: SignalR market hub when available, else polling.

``SignalRBarFeed`` subscribes to trades on ProjectX's market hub
(``rtc.topstepx.com/hubs/market``) and builds minute bars itself; it needs the
``.[live]`` extra (``signalrcore``). ``PollingBarFeed`` asks ``retrieveBars``
once per second and yields each bar once it has closed. ``make_market_feed``
picks whichever works. After a dropped connection comes back, the polling
feed calls ``on_reconnect`` so the order manager can reconcile.

Report:
    Feeds the live chart. Only closed bars are emitted, so nothing downstream
    ever sees a bar that might still change.
"""

from __future__ import annotations

import asyncio
import importlib.util
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from ilqs.broker.projectx import parse_ts
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import Bar

log = get_logger("broker.market_stream")

BarFetch = Callable[[datetime, datetime], list[Bar]]
TokenFn = Callable[[], str]


class MarketFeed(Protocol):
    """Anything that yields live bars."""

    name: str

    def history(self, minutes: int = 60) -> list[Bar]:
        """Closed bars from the last ``minutes``, to prime the chart and the desk."""
        ...

    def stream(self) -> AsyncIterator[Bar]:
        """Yield closed 1-minute bars, oldest first, forever or until stopped."""
        ...


def forming_of(feed: object) -> Bar | None:
    """The feed's forming (not yet closed) bar, for feeds that expose ``forming()``."""
    fn = getattr(feed, "forming", None)
    return fn() if callable(fn) else None


class PollingBarFeed:
    """Polls a bar fetcher and yields each new closed bar once.

    Args:
        fetch: ``(start, end) -> bars``, typically ``ProjectXClient.retrieve_bars``
            bound to a contract.
        interval: Seconds between polls.
        lookback: How far back each poll asks.
        clock: Current UTC time.
        sleep: Async sleep, injectable for tests.
        max_polls: Stop after this many polls (None runs forever).
        on_reconnect: Called once when a poll succeeds after one or more failed.
    """

    name = "polling"

    def __init__(
        self,
        fetch: BarFetch,
        interval: float = 1.0,
        lookback: timedelta = timedelta(minutes=5),
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_polls: int | None = None,
        on_reconnect: Callable[[], None] | None = None,
    ) -> None:
        self.fetch = fetch
        self.on_reconnect = on_reconnect
        self.failures = 0
        self.interval = interval
        self.lookback = lookback
        self.clock = clock
        self.sleep = sleep
        self.max_polls = max_polls
        self.last_ts: datetime | None = None
        self._forming: Bar | None = None

    def forming(self) -> Bar | None:
        """The newest bar that has not closed yet, from the last poll."""
        return self._forming

    def new_bars(self, bars: list[Bar], now: datetime) -> list[Bar]:
        """Closed bars newer than the last one emitted.

        Args:
            bars: Bars from one poll.
            now: Current time; a bar is closed once ``ts + 1 min <= now``.

        Returns:
            Bars to emit, oldest first.
        """
        fresh = [
            b
            for b in sorted(bars, key=lambda b: b.ts)
            if b.ts + timedelta(minutes=1) <= now and (self.last_ts is None or b.ts > self.last_ts)
        ]
        if fresh:
            self.last_ts = fresh[-1].ts
        return fresh

    def history(self, minutes: int = 60) -> list[Bar]:
        """Closed bars from the last ``minutes``."""
        now = self.clock()
        bars = self.fetch(now - timedelta(minutes=minutes), now)
        return [b for b in bars if b.ts + timedelta(minutes=1) <= now]

    async def stream(self) -> AsyncIterator[Bar]:
        """Poll forever (or ``max_polls`` times), yielding new closed bars."""
        polls = 0
        while self.max_polls is None or polls < self.max_polls:
            now = self.clock()
            try:
                bars = await asyncio.to_thread(self.fetch, now - self.lookback, now)
            except IlqsError as e:
                log_error(log, e.code, "poll failed", detail=e.message)
                self.failures += 1
                bars = []
            else:
                if self.failures and self.on_reconnect is not None:
                    self.on_reconnect()
                self.failures = 0
            open_bars = [b for b in bars if b.ts + timedelta(minutes=1) > now]
            self._forming = max(open_bars, key=lambda b: b.ts) if open_bars else None
            for b in self.new_bars(bars, now):
                yield b
            polls += 1
            await self.sleep(self.interval)


class MinuteBarAggregator:
    """Builds 1-minute bars from trade prints. Pure, so it is testable without SignalR."""

    def __init__(self) -> None:
        self._minute: datetime | None = None
        self._o = self._h = self._l = self._c = 0.0
        self._v = 0.0

    def on_trade(self, ts: datetime, price: float, volume: float) -> Bar | None:
        """Add one print; return the previous bar when this print opens a new minute.

        Args:
            ts: Print time, aware.
            price: Trade price.
            volume: Contracts.

        Returns:
            The completed bar, or None.
        """
        minute = ts.astimezone(UTC).replace(second=0, microsecond=0)
        done: Bar | None = None
        if self._minute is not None and minute > self._minute:
            done = self.current()
        if self._minute is None or minute > self._minute:
            self._minute, self._o, self._h, self._l, self._v = minute, price, price, price, 0.0
        elif minute < self._minute:
            return None  # late print for a closed minute; dropped
        self._h, self._l, self._c = max(self._h, price), min(self._l, price), price
        self._v += volume
        return done

    def current(self) -> Bar | None:
        """The forming bar, or None before the first print."""
        if self._minute is None:
            return None
        return Bar(ts=self._minute, o=self._o, h=self._h, l=self._l, c=self._c, v=self._v)


class SignalRBarFeed:
    """Trade prints from the ProjectX market hub, aggregated into minute bars.

    Args:
        token: Returns a valid session token (it authorises the hub).
        fetch: REST bar fetcher, for history.
        contract_id: Contract to subscribe to.
        hub_url: Market hub URL.
    """

    name = "signalr"
    HUB = "https://rtc.topstepx.com/hubs/market"

    def __init__(
        self, token: TokenFn, fetch: BarFetch, contract_id: str, hub_url: str = HUB
    ) -> None:
        self.token = token
        self.fetch = fetch
        self.contract_id = contract_id
        self.hub_url = hub_url
        self.agg = MinuteBarAggregator()

    def _on_trades(self, args: list[Any], push: Callable[[Bar], None]) -> None:
        trades = args[1] if len(args) > 1 else []
        for t in trades if isinstance(trades, list) else [trades]:
            bar = self.agg.on_trade(
                parse_ts(t["timestamp"]), float(t["price"]), float(t.get("volume", 0))
            )
            if bar is not None:
                push(bar)

    def forming(self) -> Bar | None:
        """The minute bar being built from trade prints."""
        return self.agg.current()

    def history(self, minutes: int = 60) -> list[Bar]:
        """Closed bars from the last ``minutes`` through REST."""
        now = datetime.now(UTC)
        return self.fetch(now - timedelta(minutes=minutes), now)

    async def stream(self) -> AsyncIterator[Bar]:
        """Connect, subscribe, and yield bars as minutes close."""
        from signalrcore.hub_connection_builder import HubConnectionBuilder

        token = await asyncio.to_thread(self.token)
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[Bar] = asyncio.Queue()

        def push(bar: Bar) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, bar)

        hub = (
            HubConnectionBuilder()
            .with_url(
                f"{self.hub_url}?access_token={token}",
                options={"skip_negotiation": True},
            )
            .with_automatic_reconnect({"type": "interval", "intervals": [1, 2, 5, 10]})
            .build()
        )
        hub.on("GatewayTrade", lambda args: self._on_trades(args, push))
        hub.on_open(lambda: hub.send("SubscribeContractTrades", [self.contract_id]))
        hub.on_error(
            lambda e: log_error(log, ErrorCode.E_BROKER_DISCONNECTED, "hub error", exc=str(e))
        )
        hub.start()
        try:
            while True:
                yield await queue.get()
        finally:
            hub.stop()


def signalr_available() -> bool:
    """True when the ``signalrcore`` package is importable."""
    return importlib.util.find_spec("signalrcore") is not None


def make_market_feed(
    token: TokenFn,
    fetch: BarFetch,
    contract_id: str,
    prefer_signalr: bool = True,
    on_reconnect: Callable[[], None] | None = None,
) -> MarketFeed:
    """SignalR feed when ``signalrcore`` is installed, else one-second polling.

    Args:
        token: Session token source, for the hub.
        fetch: REST bar fetcher for the contract.
        contract_id: Contract to stream.
        prefer_signalr: Set False to force polling.
        on_reconnect: Passed to the polling feed.

    Returns:
        A ``MarketFeed``.
    """
    if prefer_signalr and signalr_available():
        return SignalRBarFeed(token, fetch, contract_id)
    return PollingBarFeed(fetch, on_reconnect=on_reconnect)
