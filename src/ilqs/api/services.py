"""The ``Services`` container and the factory that fills it.

``build_services`` wires the real packages (sim, strategy, labels, llm) and
picks the venue and the data:

- ``ILQS_PROVIDER=fake``: no keys and no network. The fake model, synthetic
  bars (labeled synthetic), a synthetic live feed and the sim broker.
- otherwise: the local bar store when its files exist (else synthetic), and
  ProjectX for market data when ``TSX_USER``/``TSX_KEY`` are set and offline
  mode is off. Orders go to ProjectX only with ``TSX_ALLOW_EXECUTION=1``;
  without it the desk trades the sim broker.

Nothing here touches the network; ProjectX connects on first use.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from ilqs.api.fallbacks.market import SyntheticBarSource, SyntheticMarketFeed
from ilqs.api.fallbacks.stores import JsonResultsStore
from ilqs.api.protocols import ResultsStore, StrategyStore
from ilqs.broker.market_stream import MarketFeed, forming_of, make_market_feed
from ilqs.broker.projectx import ProjectXClient
from ilqs.broker.projectx_broker import ProjectXBroker
from ilqs.core.errors import IlqsError
from ilqs.core.interfaces import BacktestRunner, BarSource, BrokerClient
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import Bar
from ilqs.core.settings import Settings, get_settings
from ilqs.labels.store import LabelsStore
from ilqs.llm.registry import ProviderRegistry
from ilqs.sim import Backtester, SimBroker
from ilqs.strategy.io import StrategyStore as YamlStrategyStore

log = get_logger("api.services")


@dataclass
class Services:
    """Everything the API depends on.

    Attributes:
        settings: Paths, limits and switches (``offline`` is flipped at run time).
        fake: True in ``ILQS_PROVIDER=fake`` mode.
        bars: Historical bars.
        broker: Sim or live broker.
        runner: Streams backtest events.
        strategies: Strategy YAML store.
        labels: Label CSV store.
        results: Result JSON store.
        registry: LLM providers.
        market: Live bar feed.
        live_broker: True when ``broker`` sends real orders.
        clock: Desk clock; None means market time (see ``Desk``).
        pace_seconds: Wall time for one animated backtest at speed 1.
        components: Slot -> implementation name, for ``/health``.
    """

    settings: Settings
    fake: bool
    bars: BarSource
    broker: BrokerClient
    runner: BacktestRunner
    strategies: StrategyStore
    labels: LabelsStore
    results: ResultsStore
    registry: ProviderRegistry
    market: MarketFeed
    live_broker: bool = False
    clock: Callable[[], datetime] | None = None
    pace_seconds: float = 10.0
    components: dict[str, str] = field(default_factory=dict)
    on_reconnect: list[Callable[[], None]] = field(default_factory=list)


class LazyProjectXFeed:
    """Resolves the front-month contract on first use, then delegates to the best feed.

    Args:
        broker: The ProjectX broker (token, bars and contract).
        on_reconnect: Hooks run when polling recovers from a dropped connection.
    """

    name = "projectx"

    def __init__(self, broker: ProjectXBroker, on_reconnect: list[Callable[[], None]]) -> None:
        self.broker = broker
        self.hooks = on_reconnect
        self._inner: MarketFeed | None = None

    def _reconnected(self) -> None:
        for hook in self.hooks:
            hook()

    def _feed(self) -> MarketFeed:
        if self._inner is None:
            self._inner = make_market_feed(
                self.broker.token,
                self.broker.fetch_bars,
                self.broker.contract_id(),
                on_reconnect=self._reconnected,
            )
        return self._inner

    def history(self, minutes: int = 60) -> list[Bar]:
        """Recent closed bars through REST."""
        return self._feed().history(minutes)

    def forming(self) -> Bar | None:
        """The inner feed's forming bar, once the feed exists."""
        return forming_of(self._inner) if self._inner is not None else None

    async def stream(self) -> AsyncIterator[Bar]:
        """Live bars from SignalR or polling."""
        feed = await asyncio.to_thread(self._feed)
        async for bar in feed.stream():
            yield bar


class RecentFromGatewayBars:
    """Recent windows from ProjectX, older ones from the stored history.

    The stored Databento extract ends months ago, so a chart or ``get_bars`` call for
    "the last day" on a live feed must come from the gateway. Windows that start more
    than ``RECENT`` ago (backtests on prior data) still read the store. If the gateway
    fails, the store answers, so a dropped connection never blanks the chart.
    """

    RECENT = timedelta(days=14)

    def __init__(self, broker: ProjectXBroker, store: BarSource) -> None:
        self.broker = broker
        self.store = store

    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        if start >= datetime.now(UTC) - self.RECENT:
            try:
                got = self.broker.fetch_bars(start, end)
            except IlqsError as e:
                log_error(
                    log, e.code, "gateway bars failed; using stored history", detail=e.message
                )
            else:
                if got:
                    return got
        return self.store.bars(start, end)


def projectx_broker(settings: Settings) -> ProjectXBroker | None:
    """A ProjectX broker when credentials exist (env or Keychain) and offline mode is off."""
    if settings.offline:
        return None
    from ilqs.broker.credentials import load

    creds = load(settings)
    if creds is None:
        return None
    client = ProjectXClient(creds.user, creds.key, allow_execution=settings.allow_execution)
    return ProjectXBroker(client, creds.account)


def history_source(settings: Settings, fake: bool) -> BarSource:
    """The local bar store when its files exist (and not in fake mode), else synthetic bars."""
    if not fake:
        from ilqs.data.store import BarStore

        store = BarStore(settings)
        try:
            store.cache_paths()  # raises E_DATA_MISSING when no source file exists
        except IlqsError:
            log.info("local bars missing; using synthetic bars")
        else:
            return store
    return SyntheticBarSource()


def build_services(
    settings: Settings | None = None, env: Mapping[str, str] | None = None, **overrides: Any
) -> Services:
    """Assemble services for the API.

    Args:
        settings: Defaults to ``get_settings()``.
        env: Environment for added models' API keys (defaults to ``os.environ``).
            Fake mode comes from ``settings.provider`` (``ILQS_PROVIDER``), not from here.
        **overrides: Any ``Services`` field, used as given (tests inject brokers,
            feeds, scripted providers and ``pace_seconds=0``).

    Returns:
        A ready ``Services``.
    """
    s = settings or get_settings()
    fake = s.provider.lower() == "fake"
    environ = {**(os.environ if env is None else env), "ILQS_PROVIDER": s.provider}
    hooks: list[Callable[[], None]] = []
    bars = overrides.pop("bars", None) or history_source(s, fake)
    px = None if fake else projectx_broker(s)
    live = px is not None and s.allow_execution
    injected = overrides.pop("broker", None)
    broker = injected or (px if live else SimBroker(s))
    synthetic = bars if isinstance(bars, SyntheticBarSource) else SyntheticBarSource()
    if px is not None and "bars" not in overrides:
        bars = RecentFromGatewayBars(px, bars)
    market = overrides.pop("market", None) or (
        LazyProjectXFeed(px, hooks)
        if px
        else SyntheticMarketFeed(synthetic, interval=s.synthetic_bar_seconds)
    )
    services = Services(
        settings=s,
        fake=fake,
        bars=bars,
        broker=broker,
        runner=overrides.pop("runner", None) or Backtester(source=bars, pace_seconds=0.0),
        strategies=overrides.pop("strategies", None) or YamlStrategyStore(s),
        labels=overrides.pop("labels", None) or LabelsStore(s),
        results=overrides.pop("results", None) or JsonResultsStore(s.results_dir),
        registry=overrides.pop("registry", None) or ProviderRegistry(s, env=environ),
        market=market,
        live_broker=live and injected is None,
        clock=(lambda: datetime.now(UTC)) if px else None,
        on_reconnect=hooks,
    )
    for key, value in overrides.items():
        setattr(services, key, value)
    services.components = {
        k: type(getattr(services, k)).__name__
        for k in ("bars", "broker", "runner", "strategies", "labels", "results", "market")
    }
    return services
