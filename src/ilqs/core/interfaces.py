"""Protocols that let packages depend on behavior, not on each other.

``api`` wires concrete classes into these at startup; everything else only
imports the protocol.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Protocol, runtime_checkable

from ilqs.core.models import (
    AccountInfo,
    BacktestEvent,
    Bar,
    BracketOrder,
    Fill,
    StrategySpec,
)


@runtime_checkable
class BarSource(Protocol):
    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        """1-minute front-month MNQ bars with ``start <= ts < end``, UTC."""
        ...


@runtime_checkable
class BrokerClient(Protocol):
    """Implemented by the sim broker (paper) and the ProjectX broker (live)."""

    def account(self) -> AccountInfo: ...

    def submit(self, order: BracketOrder) -> str:
        """Place a bracket. Idempotent on ``order.client_id``. Returns the broker order id."""
        ...

    def cancel_all(self) -> int: ...

    def flatten(self) -> list[Fill]: ...

    def working_orders(self) -> list[BracketOrder]: ...

    def position(self) -> tuple[int, float | None]:
        """(signed qty, average price)."""
        ...


@runtime_checkable
class BacktestRunner(Protocol):
    def stream(
        self, spec: StrategySpec, mode: str, seed: int, **opts: object
    ) -> Iterator[BacktestEvent]:
        """Yield events for the app to animate; the last event is ``summary``."""
        ...
