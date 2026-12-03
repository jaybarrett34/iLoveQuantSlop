"""Simulated broker: bracket orders filled by ``FillModel`` on 1-minute bars."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from enum import StrEnum

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import (
    MNQ,
    AccountInfo,
    AccountKind,
    Bar,
    BracketOrder,
    DayStats,
    Fill,
    FillReason,
    InstrumentSpec,
    OrderLine,
    OrderType,
    Side,
    Trade,
)
from ilqs.core.settings import Settings
from ilqs.core.timeutil import parse_hhmm, to_ct
from ilqs.data.sessions import Session
from ilqs.sim.fills import FillModel, Touch
from ilqs.sim.intrabar import IntrabarPath


class LegState(StrEnum):
    PENDING = "pending"  # entry working
    OPEN = "open"  # entry filled, OCO stop and target working
    UNPROTECTED = "unprotected"  # entry filled, protective legs cancelled
    DONE = "done"


@dataclass
class _Bracket:
    order: BracketOrder
    broker_id: str
    created_index: int
    state: LegState = LegState.PENDING
    entry: Fill | None = None


@dataclass(frozen=True)
class BarUpdate:
    """What one bar did to the account: fills in time order and the trades they closed."""

    fills: list[Fill] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)


class SimBroker:
    """``BrokerClient`` over the simulated fill model.

    Orders are bracket orders (a limit, stop or market entry plus an OCO stop
    and target). An order submitted while bar ``i`` is the latest bar can first
    fill on bar ``i + 1``. Drive it with ``step`` (or the desk's ``on_bar``) in
    time order. When ``flat_by`` is set, the first bar at or after that Central
    Time (or the first bar of a new trading day)
    cancels everything and flattens at that bar's open with reason
    ``session_end``.

    Args:
        settings: Accepted so the API factory can build it; unused.
        fill_model: Fill rules; defaults to a path seeded with ``seed``.
        seed: Intrabar path seed when ``fill_model`` is not given.
        flat_by: ``HH:MM`` Central Time to be flat by, or None.
        balance: Starting balance in USD.
        spec: Contract spec.

    Report:
        Simulation (backtesting). The paper account every backtest trades
        through, with the same interface as the live ProjectX broker, so the
        strategy and the app cannot tell them apart.
    """

    name = "sim"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        fill_model: FillModel | None = None,
        seed: int = 0,
        flat_by: str | None = None,
        balance: float = 50_000.0,
        spec: InstrumentSpec = MNQ,
    ) -> None:
        self.spec = spec
        self.fills = fill_model or FillModel(IntrabarPath(seed), spec)
        self.flat_by: time | None = parse_hhmm(flat_by) if flat_by else None
        self.start_balance = balance
        self.trades: list[Trade] = []
        self._brackets: dict[str, _Bracket] = {}
        self._active: list[_Bracket] = []
        self._index = -1
        self._last_bar: Bar | None = None
        self._day: date | None = None

    # ── BrokerClient ────────────────────────────────────────────────────────

    def account(self) -> AccountInfo:
        """A practice account whose balance includes realized P&L."""
        realized = sum(t.pnl_usd for t in self.trades)
        return AccountInfo(
            account_id="sim",
            name="Simulated",
            kind=AccountKind.PRACTICE,
            balance=self.start_balance + realized,
            can_trade=True,
        )

    def submit(self, order: BracketOrder) -> str:
        """Accept a bracket; resubmitting a known ``client_id`` returns the same id."""
        known = self._brackets.get(order.client_id)
        if known is not None:
            return known.broker_id
        broker_id = f"sim-{len(self._brackets) + 1}"
        bracket = _Bracket(order, broker_id, self._index)
        self._brackets[order.client_id] = bracket
        self._active.append(bracket)
        return broker_id

    def cancel(self, client_id: str) -> bool:
        """Cancel one bracket's working entry. Returns True if something was cancelled."""
        b = self._brackets.get(client_id)
        if b is None or b.state is not LegState.PENDING:
            return False
        b.state = LegState.DONE
        return True

    def cancel_all(self) -> int:
        """Cancel every working order, including protective legs. Positions stay open."""
        n = 0
        for b in self._live():
            if b.state is LegState.PENDING:
                b.state = LegState.DONE
                n += 1
            elif b.state is LegState.OPEN:
                b.state = LegState.UNPROTECTED
                n += 2
        return n

    def flatten(self) -> list[Fill]:
        """Cancel everything and close open positions at the last close."""
        return self.close_out(FillReason.FLATTEN).fills

    def close_out(self, reason: FillReason = FillReason.SESSION_END) -> BarUpdate:
        """Cancel everything and close at the latest bar's close, stamped to its last second.

        Args:
            reason: Reason recorded on the exit fills.

        Returns:
            The exit fills and the trades they closed.
        """
        bar = self._last_bar
        if bar is None:
            self.cancel_all()
            return BarUpdate()
        return self._close_all(bar, self.fills.path.points - 1, bar.c, reason)

    def working_orders(self) -> list[BracketOrder]:
        """Brackets with a working entry or working protective legs."""
        live = (LegState.PENDING, LegState.OPEN)
        return [b.order for b in self._live() if b.state in live]

    def position(self) -> tuple[int, float | None]:
        """(signed qty, average entry price) across open brackets."""
        held = [b for b in self._live() if b.entry is not None and b.state in _HOLDING]
        qty = sum(b.order.side.sign * b.order.qty for b in held)
        if qty == 0:
            return 0, None
        cost = sum(b.order.qty * b.entry.price for b in held if b.entry is not None)
        return qty, cost / sum(b.order.qty for b in held)

    def order_lines(self) -> list[OrderLine]:
        """Working levels: entry, stop and target of each live bracket.

        Ids are ``<client_id>:<kind>``, which ``modify_line`` takes.
        """
        out: list[OrderLine] = []
        for b in self._live():
            o = b.order
            exit_side = Side.SELL if o.side is Side.BUY else Side.BUY
            levels: list[tuple[str, Side, float | None]] = []
            if b.state is LegState.PENDING:
                levels.append(("entry", o.side, o.price))
            if b.state in (LegState.PENDING, LegState.OPEN):
                levels += [("stop", exit_side, o.stop_loss), ("target", exit_side, o.take_profit)]
            for kind, side, px in levels:
                if px is not None:
                    out.append(
                        OrderLine(
                            order_id=f"{o.client_id}:{kind}",
                            kind=kind,  # type: ignore[arg-type]
                            side=side,
                            qty=o.qty,
                            price=px,
                        )
                    )
        return out

    def modify_line(self, order_id: str, price: float) -> None:
        """Move a bracket's entry, stop or target. The bracket must stay valid."""
        client_id, _, kind = order_id.rpartition(":")
        b = self._brackets.get(client_id)
        field_name = {"entry": "price", "stop": "stop_loss", "target": "take_profit"}.get(kind)
        if b is None or field_name is None or b.state not in (LegState.PENDING, LegState.OPEN):
            raise IlqsError(ErrorCode.E_DATA_MISSING, "no such working order", order_id=order_id)
        if kind == "entry" and b.state is not LegState.PENDING:
            raise IlqsError(ErrorCode.E_BROKER_REJECT, "entry already filled", order_id=order_id)
        data = b.order.model_dump() | {field_name: self.spec.round_to_tick(price)}
        try:
            b.order = BracketOrder.model_validate(data)
        except ValueError as e:
            raise IlqsError(
                ErrorCode.E_BROKER_REJECT, "invalid bracket", detail=str(e)[:200]
            ) from e

    def day_stats(self) -> DayStats:
        """Realized P&L and round trips of the current simulated day."""
        day = self._day
        today = [t for t in self.trades if day is None or Session.trading_day(t.exit_ts) == day]
        return DayStats(realized_pnl_usd=sum(t.pnl_usd for t in today), trades=len(today))

    # ── simulation ──────────────────────────────────────────────────────────

    def is_closing(self, bar: Bar) -> bool:
        """True when ``bar`` is at or after ``flat_by`` CT."""
        return self.flat_by is not None and to_ct(bar.ts).time() >= self.flat_by

    def has_exposure(self) -> bool:
        """True when any order is working or any position is open."""
        return bool(self._live())

    def on_bar(self, bar: Bar) -> list[Fill]:
        """Desk hook: advance one bar and return its fills (see ``step``)."""
        return self.step(bar).fills

    def step(self, bar: Bar, index: int | None = None) -> BarUpdate:
        """Advance to ``bar`` and fill whatever the intrabar path reaches.

        Args:
            bar: The next 1-minute bar.
            index: Its position in the run; defaults to one past the previous bar.

        Returns:
            Fills in time order and the trades they closed.
        """
        self._index = self._index + 1 if index is None else index
        day = Session.trading_day(bar.ts)
        new_day = self._day is not None and day != self._day
        self._day = day
        self._last_bar = bar
        closing = self.flat_by is not None and (new_day or self.is_closing(bar))
        if closing and self.has_exposure():
            return self._close_all(bar, 0, bar.o, FillReason.SESSION_END)
        update = BarUpdate()
        for b in self._live():
            if b.created_index < self._index:
                self._step(b, bar, update)
        update.fills.sort(key=lambda f: f.ts)
        return update

    def _step(self, b: _Bracket, bar: Bar, update: BarUpdate) -> None:
        start = 0
        o = b.order
        if b.state is LegState.PENDING:
            touch = self._entry_touch(o, bar)
            if touch is None:
                return
            b.entry = self.fills.fill(o.client_id, o.side, o.qty, bar, touch, FillReason.ENTRY)
            b.state = LegState.OPEN
            update.fills.append(b.entry)
            start = touch.point + 1
            if start >= self.fills.path.points:
                return
        if b.state is LegState.OPEN:
            hit = self.fills.bracket_exit(
                o.side, o.stop_loss, o.take_profit, bar, self._index, start
            )
            if hit is not None:
                self._exit(b, bar, hit[0], hit[1], update)

    def _live(self) -> list[_Bracket]:
        """Brackets not yet done (the done ones are dropped from the scan list)."""
        self._active = [b for b in self._active if b.state is not LegState.DONE]
        return list(self._active)

    def _entry_touch(self, o: BracketOrder, bar: Bar) -> Touch | None:
        if o.type is OrderType.MARKET or o.price is None:
            return Touch(0, self.fills.adverse_tick(bar.o, o.side))
        if o.type is OrderType.STOP:
            return self.fills.stop(o.side, o.price, bar, self._index)
        return self.fills.limit(o.side, o.price, bar, self._index)

    def _exit(
        self, b: _Bracket, bar: Bar, touch: Touch, reason: FillReason, update: BarUpdate
    ) -> None:
        assert b.entry is not None
        o = b.order
        exit_side = Side.SELL if o.side is Side.BUY else Side.BUY
        f = self.fills.fill(o.client_id, exit_side, o.qty, bar, touch, reason)
        t = self.fills.trade(b.entry, f, o.source)
        b.state = LegState.DONE
        self.trades.append(t)
        update.fills.append(f)
        update.trades.append(t)

    def _close_all(self, bar: Bar, point: int, price: float, reason: FillReason) -> BarUpdate:
        update = BarUpdate()
        for b in self._live():
            if b.state is LegState.PENDING:
                b.state = LegState.DONE
            elif b.state in _HOLDING:
                exit_side = Side.SELL if b.order.side is Side.BUY else Side.BUY
                touch = Touch(point, self.fills.adverse_tick(price, exit_side))
                self._exit(b, bar, touch, reason, update)
        return update


_HOLDING = (LegState.OPEN, LegState.UNPROTECTED)
