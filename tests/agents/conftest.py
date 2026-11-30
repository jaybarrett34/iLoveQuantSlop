"""Fixtures for tests/agents: fake backends for the tool registry, trades and reviews.

Nothing here calls a real model or the network. Models are ``FakeProvider``s
with scripted replies; backends are small in-memory stand-ins.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest

from ilqs.core.models import (
    BacktestEvent,
    Bar,
    EntryRule,
    FillReason,
    LLMRequest,
    Side,
    StrategySpec,
    Trade,
    TradeReview,
)
from ilqs.llm.base import FakeProvider
from ilqs.tools.catalog import ToolDeps, build_registry
from ilqs.tools.registry import ToolRegistry

SUMMARY = {"trades": 3, "wins": 2, "win_rate": 0.6667, "net_usd": 42.5}


class ListBars:
    """``BarSource`` over a fixed list."""

    def __init__(self, bars: list[Bar]) -> None:
        self._bars = bars
        self.requests: list[tuple[datetime, datetime]] = []

    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        self.requests.append((start, end))
        return [b for b in self._bars if start <= b.ts < end]


class MemoryStrategies:
    """In-memory strategy store."""

    def __init__(self, specs: list[StrategySpec]) -> None:
        self.specs = {s.name: s for s in specs}

    def list(self) -> list[StrategySpec]:
        return list(self.specs.values())

    def get(self, name: str) -> StrategySpec:
        return self.specs[name]

    def save(self, spec: StrategySpec) -> str:
        self.specs[spec.name] = spec
        return f"strategies/{spec.name}.yml"


class FakeRunner:
    """``BacktestRunner`` that streams start, one trade and a fixed summary."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, int, dict[str, Any]]] = []

    def stream(self, spec: StrategySpec, mode: str, seed: int, **opts: object) -> Iterator[Any]:
        self.calls.append((spec.name, mode, seed, dict(opts)))
        run_id = f"{mode}-{spec.name}-{seed}"
        yield BacktestEvent(run_id=run_id, seq=0, kind="start", payload={"mode": mode})
        yield BacktestEvent(run_id=run_id, seq=1, kind="trade_closed", payload={})
        yield BacktestEvent(run_id=run_id, seq=2, kind="summary", payload=dict(SUMMARY))


class ScriptedProvider(FakeProvider):
    """``FakeProvider`` whose replies come from a list of ``(text, meta)`` pairs."""

    def __init__(
        self,
        replies: list[tuple[str, dict[str, Any]]],
        supports_tools: bool = False,
        on_call: Callable[[LLMRequest], None] | None = None,
    ) -> None:
        super().__init__()
        self.replies = list(replies)
        self.supports_tools = supports_tools
        self.on_call = on_call

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        self.calls.append(req)
        if self.on_call is not None:
            self.on_call(req)
        return self.replies.pop(0)


def spec(name: str = "trend_pullback") -> StrategySpec:
    return StrategySpec(
        name=name,
        description="pullback to ema20 in trend",
        entry=EntryRule(when="close > ema20"),
        source="seed",
    )


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def session_bars(bars_factory: Callable[..., list[Bar]]) -> list[Bar]:
    """One synthetic RTH session (390 bars from 08:30 CT)."""
    return bars_factory(seed_name="agents-session")


@pytest.fixture
def registry(runner: FakeRunner, session_bars: list[Bar]) -> ToolRegistry:
    """The real desk tool registry over fake backends."""
    deps = ToolDeps(
        bar_source=ListBars(session_bars),
        strategies=MemoryStrategies([spec()]),
        backtester=runner,
        max_qty=2,
    )
    return build_registry(deps)


@pytest.fixture
def make_trade(session_bars: list[Bar]) -> Callable[..., Trade]:
    """``make_trade(client_id, entry_index, hold, side)``: a trade on the session bars."""

    def make(
        client_id: str = "acct123-ord9",
        entry_index: int = 60,
        hold: int = 12,
        side: Side = Side.BUY,
        reason: FillReason = FillReason.TAKE_PROFIT,
    ) -> Trade:
        entry_bar = session_bars[entry_index]
        exit_bar = session_bars[entry_index + hold]
        entry_ts = entry_bar.ts + timedelta(seconds=20)
        pnl_points = (exit_bar.c - entry_bar.o) * side.sign
        return Trade(
            client_id=client_id,
            side=side,
            qty=1,
            entry_ts=entry_ts,
            entry_price=entry_bar.o,
            exit_ts=exit_bar.ts + timedelta(seconds=40),
            exit_price=exit_bar.c,
            exit_reason=reason,
            pnl_ticks=pnl_points * 4,
            pnl_usd=pnl_points * 2,
        )

    return make


@pytest.fixture
def review_json() -> Callable[..., str]:
    """``review_json(lesson=...)``: a valid TradeReview reply as the model would write it."""

    def make(
        lesson: str = "Skip longs under the prior-day low before 09:00 CT.",
        trade_id: str = "model-made-up-id",
    ) -> str:
        return TradeReview(
            trade_id=trade_id,
            setup="Pullback to EMA20 in an uptrend.",
            execution="Entry at the planned limit; stop under the swing low.",
            mistakes="None.",
            rule_violations=[],
            lesson=lesson,
        ).model_dump_json()

    return make


@pytest.fixture
def scripted() -> Callable[..., ScriptedProvider]:
    """``scripted(replies, supports_tools=False, on_call=None)``: a provider with fixed replies.

    ``replies`` items are reply texts or ``(text, meta)`` pairs.
    """

    def make(
        replies: list[str | tuple[str, dict[str, Any]]],
        supports_tools: bool = False,
        on_call: Callable[[LLMRequest], None] | None = None,
    ) -> ScriptedProvider:
        pairs = [r if isinstance(r, tuple) else (r, {}) for r in replies]
        return ScriptedProvider(pairs, supports_tools=supports_tools, on_call=on_call)

    return make
