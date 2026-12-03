"""The desk: drafted tickets, guardrail, auto-approve and the order manager in one place.

Report:
    The order-ticket flow (agents with a human on the loop, M5 and M6). A
    ticket drafted by the assistant or the human is checked by the
    deterministic guardrail; it is sent only when a human approves it, or when
    the human-enabled auto-approve policy releases it. Every draft, verdict
    and send is an event in ``artifacts/<desk run>/events.jsonl``.
"""

from __future__ import annotations

import threading
import uuid
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from ilqs.api.fallbacks.indicators import atr
from ilqs.api.schemas import (
    ApproveResult,
    DraftRequest,
    FillMessage,
    StateMessage,
    SubmitResponse,
    TicketView,
)
from ilqs.broker.account_guard import ExecutionGate
from ilqs.broker.events import EventLog
from ilqs.broker.market_stream import MarketFeed
from ilqs.broker.order_manager import OrderManager
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.interfaces import BarSource as BarSourceLike
from ilqs.core.interfaces import BrokerClient
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import (
    MNQ,
    Bar,
    BracketOrder,
    DayStats,
    DeskState,
    Fill,
    GuardrailVerdict,
    OrderLine,
    OrderSource,
)
from ilqs.core.settings import Settings
from ilqs.guardrail.checks import Guardrail, GuardState, risk_usd
from ilqs.guardrail.policy import AutoApprovePolicy
from ilqs.llm.calibration import ConfidenceCalibration

log = get_logger("api.desk")


class Desk:
    """Owns live state for one account.

    Args:
        settings: Limits and the execution switch.
        broker: Paper or live broker.
        market: Live bar feed (for priming history).
        live: True when the broker sends real orders.
        events: Event log for every action.
        calibrate: The server's stated-to-calibrated confidence map. With no
            fitted calibrator it is the identity, labeled as such, and
            auto-approve stays shut.
        clock: Current time. None means market time: one minute after the
            last bar seen, which keeps the synthetic desk inside its session.
    """

    def __init__(
        self,
        settings: Settings,
        broker: BrokerClient,
        market: MarketFeed,
        live: bool,
        events: EventLog,
        calibrate: ConfidenceCalibration | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = settings
        self.broker = broker
        self.market = market
        self.live = live
        self.events = events
        self.calibrate = calibrate or ConfidenceCalibration()
        self.clock = clock
        self.orders = OrderManager(broker, ExecutionGate(settings.allow_execution, live), events)
        self.guardrail = Guardrail.from_settings(settings)
        self.policy = AutoApprovePolicy.from_settings(settings)
        if not live and settings.practice_relaxed_auto:
            self.policy.relaxed_max_per_day = settings.practice_auto_max_per_day
        self.bars: deque[Bar] = deque(maxlen=600)
        self.drafts: dict[str, BracketOrder] = {}
        self._lock = threading.RLock()
        self._primed = False
        self._tick: Bar | None = None

    # ── market state ────────────────────────────────────────────────────────

    def prime(self) -> None:
        """Load recent history once so prices and ATR exist before the first live bar."""
        with self._lock:
            if self._primed:
                return
            self._primed = True
        try:
            history = self.market.history(60)
        except IlqsError as e:
            log_error(log, e.code, "history failed", detail=e.message)
            return
        for bar in history:
            self.on_bar(bar)

    def on_bar(self, bar: Bar) -> list[dict[str, Any]]:
        """Add a closed bar and let a paper broker fill against it.

        Returns:
            Messages for market subscribers: one per fill, then the desk state.
        """
        with self._lock:
            if self.bars and bar.ts <= self.bars[-1].ts:
                return []
            self.bars.append(bar)
            step = getattr(self.broker, "on_bar", None)
            fills: list[Fill] = list(step(bar) or []) if callable(step) else []
            for f in fills:
                self.events.emit("fill", **f.model_dump(mode="json"))
            msgs: list[dict[str, Any]] = [
                FillMessage(fill=f).model_dump(mode="json") for f in fills
            ]
            msgs.append(StateMessage(state=self.state()).model_dump(mode="json"))
            return msgs

    def on_tick(self, bar: Bar) -> None:
        """Record the forming bar so ``last_price`` is live between bar closes."""
        with self._lock:
            if not self.bars or bar.ts > self.bars[-1].ts:
                self._tick = bar

    def on_reconnect(self) -> None:
        """Reconcile with the broker after the market connection comes back."""
        with self._lock:
            self.orders.reconcile()

    def now(self) -> datetime:
        """Desk time (see ``clock``)."""
        if self.clock is not None:
            return self.clock()
        return self.bars[-1].ts + timedelta(minutes=1) if self.bars else datetime.now(UTC)

    def quote(self) -> tuple[float | None, float | None]:
        """Last price and 1-minute ATR(14)."""
        self.prime()
        with self._lock:
            return self.last_price, atr(list(self.bars))

    @property
    def last_price(self) -> float | None:
        """Latest trade: the forming bar's close, else the last closed bar's."""
        tick = self._tick
        if tick is not None and (not self.bars or tick.ts > self.bars[-1].ts):
            return tick.c
        return self.bars[-1].c if self.bars else None

    def guard_state(self) -> GuardState:
        """Inputs the guardrail needs, read fresh from the broker."""
        qty, _ = self.broker.position()
        return GuardState(
            now=self.now(),
            last_price=self.last_price,
            atr=atr(list(self.bars)),
            position_qty=qty,
            day_pnl_usd=self.day_pnl(),
            account=self.broker.account(),
            allow_execution=self.settings.allow_execution,
            paper=not self.live,
        )

    def day_stats(self) -> DayStats:
        """Realized day results from the broker (zeros when it cannot say)."""
        fn = getattr(self.broker, "day_stats", None)
        if not callable(fn):
            return DayStats()
        try:
            stats = fn()
        except IlqsError as e:
            log_error(log, e.code, "day stats failed", detail=e.message)
            return DayStats()
        return stats if isinstance(stats, DayStats) else DayStats()

    def unrealized(self, qty: int, avg: float | None) -> float:
        """Open P&L of the position at the latest trade."""
        last = self.last_price
        if not qty or avg is None or last is None:
            return 0.0
        return (last - avg) * qty * MNQ.point_value

    def order_lines(self) -> list[OrderLine]:
        """Working price levels for the chart (empty for brokers that cannot say)."""
        fn = getattr(self.broker, "order_lines", None)
        if not callable(fn):
            return []
        try:
            lines = fn()
        except IlqsError as e:
            log_error(log, e.code, "order lines failed", detail=e.message)
            return []
        return list(lines)

    def day_pnl(self) -> float:
        """Day P&L: realized net of fees plus open P&L; a broker's own figure wins."""
        value = getattr(self.broker, "day_pnl_usd", None)
        if isinstance(value, int | float):
            return float(value)
        stats = self.day_stats()
        qty, avg = self.broker.position()
        return stats.realized_pnl_usd - stats.fees_usd + self.unrealized(qty, avg)

    # ── tickets ─────────────────────────────────────────────────────────────

    def _verdict(self, ticket: BracketOrder) -> GuardrailVerdict:
        verdict = self.guardrail.check(ticket, self.guard_state())
        self.events.emit(
            "guardrail",
            client_id=ticket.client_id,
            passed=verdict.passed,
            failed=[c.name for c in verdict.checks if not c.passed],
        )
        return verdict

    def _submit(self, ticket: BracketOrder, source: OrderSource) -> SubmitResponse:
        order = ticket.model_copy(update={"source": source})
        res = self.orders.submit(order)
        self.drafts[ticket.client_id] = order
        return SubmitResponse(
            client_id=res.client_id,
            broker_order_id=res.broker_order_id,
            duplicate=res.duplicate,
            source=source,
        )

    def draft_ticket(self, ticket: BracketOrder, confidence: float | None = None) -> TicketView:
        """Store, check and maybe auto-release a ticket.

        Calibration happens here, on the server, and nowhere else: auto-approve
        reads only a value a fitted calibrator produced.

        Args:
            ticket: The bracket.
            confidence: The stated confidence, if any.

        Returns:
            The ticket with its verdict, auto-approve decision and send result.
        """
        self.prime()
        cal = self.calibrate(confidence)
        with self._lock:
            if self.orders.was_sent(ticket.client_id):
                raise IlqsError(
                    ErrorCode.E_DUPLICATE_ORDER, "ticket already sent", client_id=ticket.client_id
                )
            self.drafts[ticket.client_id] = ticket
            self.events.emit(
                "ticket_drafted",
                **ticket.model_dump(mode="json"),
                stated_confidence=confidence,
                calibrated_confidence=cal.value,
                calibration=cal.method,
            )
            verdict = self._verdict(ticket)
            state = self.guard_state()
            auto = self.policy.decide(verdict, cal.trusted, state.account, state.now)
            submitted = None
            if auto.approve:
                submitted = self._submit(ticket, OrderSource.AI_AUTO)
                self.policy.record(state.now)
            reward = abs(ticket.take_profit - (ticket.price or 0.0)) * MNQ.point_value * ticket.qty
            return TicketView(
                ticket=ticket,
                verdict=verdict,
                auto=auto,
                risk_usd=risk_usd(ticket),
                reward_usd=reward,
                calibrated_confidence=cal.value,
                calibration=cal.method,
                submitted=submitted,
            )

    def draft(self, req: DraftRequest) -> TicketView:
        """Build a ticket from request fields and run ``draft_ticket``.

        Raises:
            IlqsError: ``E_GUARDRAIL_BLOCK`` for a malformed bracket.
        """
        cid = req.client_id or f"t-{uuid.uuid4().hex[:12]}"
        try:
            ticket = BracketOrder(
                client_id=cid,
                side=req.side,
                qty=req.qty,
                price=req.price,
                stop_loss=req.stop_loss,
                take_profit=req.take_profit,
                source=req.source,
                note=req.note,
            )
        except ValidationError as e:
            raise IlqsError(
                ErrorCode.E_GUARDRAIL_BLOCK, "invalid bracket", detail=str(e)[:300]
            ) from e
        return self.draft_ticket(ticket, confidence=req.confidence)

    def approve(self, client_id: str, ticket: BracketOrder | None = None) -> ApproveResult:
        """Human approval: re-run the guardrail on current state, then send.

        Args:
            client_id: The drafted ticket's id.
            ticket: The ticket as the app holds it; used only if this process
                has no draft with that id (for example after a restart).

        Returns:
            Whether it was sent, why not if not, and the desk state.

        Raises:
            IlqsError: ``E_DATA_MISSING`` for an unknown id with no ticket.
        """
        with self._lock:
            draft = self.drafts.get(client_id)
            if draft is None and ticket is not None and ticket.client_id == client_id:
                draft = ticket
                self.drafts[client_id] = ticket
            elif (
                draft is not None
                and ticket is not None
                and ticket.client_id == client_id
                and not self.orders.was_sent(client_id)
                and ticket != draft
            ):
                # Edited on the chart before approval: keep the draft's origin.
                draft = ticket.model_copy(update={"source": draft.source})
                self.drafts[client_id] = draft
                self.events.emit("ticket_edited", **draft.model_dump(mode="json"))
            if draft is None:
                raise IlqsError(ErrorCode.E_DATA_MISSING, "no such ticket", client_id=client_id)
            human = draft.source is OrderSource.HUMAN
            source = OrderSource.HUMAN if human else OrderSource.AI_APPROVED
            if self.orders.was_sent(client_id):
                sub = self._submit(draft, draft.source)
                return ApproveResult(
                    accepted=True,
                    message="Already working at broker",
                    submitted=sub,
                    state=self.state(),
                )
            verdict = self._verdict(draft)
            if not verdict.passed:
                failed = "; ".join(c.reason for c in verdict.checks if not c.passed)
                return ApproveResult(
                    accepted=False,
                    message=f"Refused by guardrail: {failed}",
                    verdict=verdict,
                    error_code=str(ErrorCode.E_GUARDRAIL_BLOCK),
                    state=self.state(),
                )
            try:
                sub = self._submit(draft, source)
            except IlqsError as e:
                return ApproveResult(
                    accepted=False,
                    message=e.message,
                    verdict=verdict,
                    error_code=str(e.code),
                    state=self.state(),
                )
            return ApproveResult(
                accepted=True,
                message="Working at broker",
                verdict=verdict,
                submitted=sub,
                state=self.state(),
            )

    def reject(self, client_id: str) -> None:
        """Drop an unsent draft."""
        with self._lock:
            if not self.orders.was_sent(client_id) and self.drafts.pop(client_id, None):
                self.events.emit("ticket_rejected", client_id=client_id)

    def cancel_all(self) -> int:
        """Cancel every working order."""
        with self._lock:
            return self.orders.cancel_all()

    def flatten(self) -> list[Fill]:
        """Cancel and close everything."""
        with self._lock:
            return self.orders.flatten()

    def set_auto_approve(self, enabled: bool) -> DeskState:
        """Human switch for the auto-approve policy."""
        self.policy.enabled = enabled
        self.events.emit("auto_approve", enabled=enabled)
        return self.state()

    def state(self) -> DeskState:
        """Everything the live-orders bar shows."""
        self.prime()
        with self._lock:
            qty, avg = self.broker.position()
            stats = self.day_stats()
            open_pnl = self.unrealized(qty, avg)
            own = getattr(self.broker, "day_pnl_usd", None)
            day = (
                float(own)
                if isinstance(own, int | float)
                else stats.realized_pnl_usd - stats.fees_usd + open_pnl
            )
            return DeskState(
                last_price=self.last_price,
                position_qty=qty,
                position_avg=avg,
                working=self.broker.working_orders(),
                day_pnl_usd=day,
                auto_approve=self.policy.enabled,
                auto_approved_today=self.policy.approved_today(self.now()),
                account=self.broker.account(),
                lines=self.order_lines(),
                unrealized_pnl_usd=open_pnl,
                realized_pnl_usd=stats.realized_pnl_usd,
                fees_usd=stats.fees_usd,
                trades_today=stats.trades,
            )

    def modify_line(self, order_id: str, price: float) -> DeskState:
        """Human drag on the chart: move one working order, then return the new state.

        Raises:
            IlqsError: From the execution gate, ``E_CONFIG`` when the broker cannot
                modify, or the broker's own rejection.
        """
        if price <= 0:
            raise IlqsError(ErrorCode.E_GUARDRAIL_BLOCK, "price must be positive")
        with self._lock:
            self.orders.modify_line(order_id, MNQ.round_to_tick(price))
            return self.state()


class DeskFirstBars:
    """Bars the chart shows first, then stored history for anything older.

    The desk's live (or simulated) bars win on any shared timestamp, so ``get_bars`` and the
    chart never disagree. ``latest`` serves "the last N bars" without a time window.
    """

    def __init__(self, desk: Desk, history: BarSourceLike | None) -> None:
        self.desk = desk
        self.history = history

    def latest(self, n: int) -> list[Bar]:
        live = list(self.desk.bars)
        if len(live) >= n or self.history is None:
            return live[-n:]
        end = live[0].ts if live else self.desk.now()
        older = self.history.bars(end - timedelta(days=4), end)
        return [*older, *live][-n:]

    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        live = {b.ts: b for b in self.desk.bars if start <= b.ts < end}
        hist = self.history.bars(start, end) if self.history is not None else []
        merged = {b.ts: b for b in hist} | live
        return [merged[k] for k in sorted(merged)]
