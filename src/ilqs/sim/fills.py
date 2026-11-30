"""Fill rules for simulated orders, applied to the simulated intrabar path.

Rules (PRD 4.2):

- A limit fills only when the path trades at least one tick through it; a touch
  is not enough. It fills at the limit price, or at the open when the bar gaps
  through a resting order (which is never worse than the limit).
- A stop triggers when the path reaches it and fills at the trigger, or at the
  open when the bar gaps through it (which is worse), rounded to the tick
  against the trader. A stop that goes live mid-bar with price already through
  it (a protective leg after a gapped entry) fills at that second's price.
- When a stop and a target of the same bracket would both fill inside one bar,
  the one the path reaches first wins; on the same second the stop wins.
- Round-turn cost comes from ``InstrumentSpec.cost_ticks_round_turn``.

The "no fill inside the bar that created the order" rule is enforced by the
caller (``SimBroker``), which never asks about the creating bar.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from ilqs.core.models import MNQ, Bar, Fill, FillReason, InstrumentSpec, OrderSource, Side, Trade
from ilqs.sim.intrabar import IntrabarPath

_EPS = 1e-9


@dataclass(frozen=True)
class Touch:
    """Where on the intrabar path an order fills.

    Attributes:
        point: Index into the intrabar path (the second inside the bar).
        price: Fill price, on the tick grid.
    """

    point: int
    price: float


class FillModel:
    """Decides if, when and at what price a resting order fills inside a bar.

    Args:
        path: The seeded intrabar path generator.
        spec: Contract spec (tick size, tick value, round-turn cost).

    Report:
        Simulation (backtesting). Encodes the conservative fill assumptions
        every backtest and Monte Carlo number depends on: limits need price to
        trade through, stops slip on gaps, and every round turn pays 2.77 ticks.
    """

    def __init__(self, path: IntrabarPath, spec: InstrumentSpec = MNQ) -> None:
        self.path = path
        self.spec = spec

    # ── single orders ───────────────────────────────────────────────────────

    def limit(self, side: Side, price: float, bar: Bar, index: int, start: int = 0) -> Touch | None:
        """First fill of a resting limit order from path point ``start`` on.

        Args:
            side: Side of the limit order.
            price: Limit price.
            bar: The 1-minute bar.
            index: Bar position in the run (seeds the path).
            start: First path point the order is live for.

        Returns:
            The fill, or None if price never trades one tick through.
        """
        extreme = bar.l if side is Side.BUY else bar.h
        if side.sign * (price - extreme) < self.spec.tick_size - _EPS:
            return None  # the bar never trades through: no need to draw a path
        path = self.path.prices(bar, index)[start:]
        through = side.sign * (price - path) >= self.spec.tick_size - _EPS
        k = _first(through)
        if k is None:
            return None
        px = price
        if k == 0 and start == 0:  # gap through a resting order: the open is the next price
            px = min(price, bar.o) if side is Side.BUY else max(price, bar.o)
        return Touch(start + k, self.spec.round_to_tick(px))

    def stop(
        self, side: Side, trigger: float, bar: Bar, index: int, start: int = 0
    ) -> Touch | None:
        """First fill of a resting stop order from path point ``start`` on.

        Args:
            side: Side of the stop order (SELL protects a long).
            trigger: Stop trigger price.
            bar: The 1-minute bar.
            index: Bar position in the run.
            start: First path point the order is live for.

        Returns:
            The fill at the trigger or worse, or None if not triggered.
        """
        extreme = bar.h if side is Side.BUY else bar.l
        if side.sign * (extreme - trigger) < -_EPS:
            return None  # the bar never reaches the trigger
        path = self.path.prices(bar, index)[start:]
        hit = side.sign * (path - trigger) >= -_EPS
        k = _first(hit)
        if k is None:
            return None
        px = trigger
        if k == 0:  # already through when it goes live: the open, or the price at ``start``
            px = max(trigger, path[0]) if side is Side.BUY else min(trigger, path[0])
        return Touch(start + k, self.adverse_tick(px, side))

    # ── brackets ────────────────────────────────────────────────────────────

    def bracket_exit(
        self,
        entry_side: Side,
        stop: float,
        target: float,
        bar: Bar,
        index: int,
        start: int = 0,
    ) -> tuple[Touch, FillReason] | None:
        """Which leg of an OCO stop/target pair fills first, if either.

        Args:
            entry_side: Side of the position's entry.
            stop: Stop-loss trigger.
            target: Take-profit limit.
            bar: The 1-minute bar.
            index: Bar position in the run.
            start: First path point the legs are live for.

        Returns:
            (fill, reason) for the winning leg, or None if neither fills.
        """
        exit_side = Side.SELL if entry_side is Side.BUY else Side.BUY
        s = self.stop(exit_side, stop, bar, index, start)
        t = self.limit(exit_side, target, bar, index, start)
        if s is not None and (t is None or s.point <= t.point):
            return s, FillReason.STOP_LOSS
        if t is not None:
            return t, FillReason.TAKE_PROFIT
        return None

    # ── helpers ─────────────────────────────────────────────────────────────

    def adverse_tick(self, price: float, side: Side) -> float:
        """Round ``price`` to the tick grid against a trader on ``side``."""
        q = price / self.spec.tick_size
        ticks = math.ceil(q - _EPS) if side is Side.BUY else math.floor(q + _EPS)
        return round(ticks * self.spec.tick_size, 10)

    def fill(
        self, client_id: str, side: Side, qty: int, bar: Bar, touch: Touch, reason: FillReason
    ) -> Fill:
        """A ``Fill`` stamped to the second of ``touch`` inside ``bar``."""
        return Fill(
            client_id=client_id,
            ts=self.path.timestamp(bar, touch.point),
            side=side,
            qty=qty,
            price=touch.price,
            reason=reason,
        )

    def trade(
        self, entry: Fill, exit_fill: Fill, source: OrderSource = OrderSource.STRATEGY
    ) -> Trade:
        """Pair an entry and its exit into a round turn, net of the round-turn cost."""
        move = (exit_fill.price - entry.price) * entry.side.sign
        ticks = move / self.spec.tick_size - self.spec.cost_ticks_round_turn
        return Trade(
            client_id=entry.client_id,
            side=entry.side,
            qty=entry.qty,
            entry_ts=entry.ts,
            entry_price=entry.price,
            exit_ts=exit_fill.ts,
            exit_price=exit_fill.price,
            exit_reason=exit_fill.reason,
            pnl_ticks=ticks,
            pnl_usd=ticks * self.spec.tick_value * entry.qty,
            source=source,
        )


def _first(mask: npt.NDArray[np.bool_]) -> int | None:
    hits = np.flatnonzero(mask)
    return int(hits[0]) if hits.size else None
