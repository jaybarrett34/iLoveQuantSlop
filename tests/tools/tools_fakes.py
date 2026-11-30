"""In-memory fakes for every capability the desk tools take (tests/tools only).

Unique module name so it cannot clash with other packages' helpers. Nothing here
touches the network, a real broker or the repo tree.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Any

from ilqs.core.models import (
    AccountInfo,
    AccountKind,
    BacktestEvent,
    Bar,
    BracketOrder,
    Fill,
    StrategySpec,
)


class SpyBroker:
    """A ``BrokerClient`` that records every method that could change state."""

    def __init__(self) -> None:
        self.submitted: list[BracketOrder] = []
        self.cancels = 0
        self.flattens = 0

    def account(self) -> AccountInfo:
        return AccountInfo(
            account_id="sim", name="sim", kind=AccountKind.PRACTICE, balance=0.0, can_trade=True
        )

    def submit(self, order: BracketOrder) -> str:
        self.submitted.append(order)
        return "never"

    def cancel_all(self) -> int:
        self.cancels += 1
        return 0

    def flatten(self) -> list[Fill]:
        self.flattens += 1
        return []

    def working_orders(self) -> list[BracketOrder]:
        return []

    def position(self) -> tuple[int, float | None]:
        return 0, None


class MemoryStore:
    """A ``StrategyStore`` backed by a dict."""

    def __init__(self, specs: Sequence[StrategySpec] = ()) -> None:
        self.specs = {s.name: s for s in specs}
        self.saved: list[StrategySpec] = []

    def list(self) -> Sequence[StrategySpec]:
        return list(self.specs.values())

    def get(self, name: str) -> StrategySpec:
        return self.specs[name]

    def save(self, spec: StrategySpec) -> object:
        self.saved.append(spec)
        self.specs[spec.name] = spec
        return f"memory://{spec.name}"


class ListBarSource:
    """Returns every bar it holds, ignoring the requested range (a sloppy source)."""

    def __init__(self, bars: Sequence[Bar]) -> None:
        self._bars = list(bars)

    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        return list(self._bars)


class ScriptedRunner:
    """A ``BacktestRunner`` that replays fixed events and records what it was asked."""

    def __init__(self, events: Sequence[BacktestEvent]) -> None:
        self.events = list(events)
        self.calls: list[tuple[str, str, int, dict[str, object]]] = []

    def stream(
        self, spec: StrategySpec, mode: str, seed: int, **opts: object
    ) -> Iterator[BacktestEvent]:
        self.calls.append((spec.name, mode, seed, opts))
        yield from self.events


SPEC: dict[str, Any] = {
    "name": "test_pullback",
    "description": "Buy a pullback to the 20 EMA in an uptrend.",
    "entry": {"when": "close > ema20", "side": "buy"},
}
