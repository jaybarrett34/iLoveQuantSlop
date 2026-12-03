"""Order manager: one path for every order, paper or live.

Report:
    The only code that sends an order. Submits are idempotent on the ticket's
    ``client_id`` (a retry or double click never makes two orders), every
    action is logged as an event, and nothing is sent unless the execution
    gate allows it: the ``TSX_ALLOW_EXECUTION`` switch for live brokers and a
    non-live-funded account always. ``reconcile`` re-reads the broker after a
    reconnect so local state never outlives the truth.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from ilqs.broker.account_guard import ExecutionGate
from ilqs.broker.events import EventLog
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.interfaces import BrokerClient
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import BracketOrder, Fill

log = get_logger("broker.order_manager")


@dataclass(frozen=True)
class SubmitResult:
    """Outcome of a submit. ``duplicate`` is True when the id was already sent."""

    client_id: str
    broker_order_id: str
    duplicate: bool


@dataclass
class ReconcileReport:
    """What the broker says after a reconcile."""

    position_qty: int
    position_avg: float | None
    working: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)


class OrderManager:
    """Gated, idempotent, logged access to a ``BrokerClient``.

    Args:
        broker: Paper or live broker.
        gate: Decides whether sending is allowed.
        events: Where actions are logged.
    """

    def __init__(
        self, broker: BrokerClient, gate: ExecutionGate, events: EventLog | None = None
    ) -> None:
        self.broker = broker
        self.gate = gate
        self.events = events or EventLog()
        self._sent: dict[str, str] = {}
        self._lock = threading.RLock()

    def _guarded(self, action: str) -> None:
        try:
            self.gate.require(self.broker.account())
        except IlqsError as e:
            log_error(log, e.code, "action blocked", action=action)
            self.events.emit("blocked", action=action, error_code=str(e.code), message=e.message)
            raise

    def submit(self, order: BracketOrder) -> SubmitResult:
        """Send a bracket once per ``client_id``.

        Args:
            order: The bracket order.

        Returns:
            The broker order id; a repeat returns the first id with ``duplicate=True``.

        Raises:
            IlqsError: From the gate, or ``E_BROKER_REJECT`` from the broker.
        """
        with self._lock:
            if order.client_id in self._sent:
                oid = self._sent[order.client_id]
                self.events.emit(
                    "duplicate_ignored", client_id=order.client_id, broker_order_id=oid
                )
                return SubmitResult(order.client_id, oid, duplicate=True)
            self._guarded("submit")
            try:
                oid = self.broker.submit(order)
            except IlqsError as e:
                log_error(log, e.code, "broker rejected order", client_id=order.client_id)
                self.events.emit("rejected", client_id=order.client_id, error_code=str(e.code))
                raise
            self._sent[order.client_id] = oid
            self.events.emit(
                "order_submitted", broker_order_id=oid, **order.model_dump(mode="json")
            )
            return SubmitResult(order.client_id, oid, duplicate=False)

    def cancel_all(self) -> int:
        """Cancel every working order. Allowed whenever the account is permitted."""
        self._guarded("cancel_all")
        n = self.broker.cancel_all()
        self.events.emit("cancel_all", cancelled=n)
        return n

    def modify_line(self, order_id: str, price: float) -> None:
        """Move one working order. Same gate as a submit.

        Raises:
            IlqsError: From the gate, ``E_CONFIG`` if the broker cannot modify, or
                the broker's rejection.
        """
        fn = getattr(self.broker, "modify_line", None)
        if not callable(fn):
            raise IlqsError(ErrorCode.E_CONFIG, "this broker cannot modify orders")
        with self._lock:
            self._guarded("modify")
            try:
                fn(order_id, price)
            except IlqsError as e:
                log_error(log, e.code, "broker rejected modify", order_id=order_id)
                self.events.emit("rejected", order_id=order_id, error_code=str(e.code))
                raise
            self.events.emit("order_modified", order_id=order_id, price=price)

    def flatten(self) -> list[Fill]:
        """Cancel working orders and close the position."""
        self._guarded("flatten")
        fills = self.broker.flatten()
        self.events.emit("flatten", fills=[f.model_dump(mode="json") for f in fills])
        return fills

    def reconcile(self) -> ReconcileReport:
        """Re-read the broker and drop local ids that are no longer working.

        Submitted ids stay remembered so idempotency survives the reconcile;
        only the working set is refreshed.
        """
        with self._lock:
            qty, avg = self.broker.position()
            working = [o.client_id for o in self.broker.working_orders()]
            for cid in working:
                self._sent.setdefault(cid, cid)
            dropped = [cid for cid in self._sent if cid not in working]
        report = ReconcileReport(qty, avg, working, dropped)
        self.events.emit(
            "reconciled",
            position_qty=qty,
            position_avg=avg,
            working=working,
            no_longer_working=dropped,
        )
        return report

    def was_sent(self, client_id: str) -> bool:
        """True if this id was submitted through this manager."""
        return client_id in self._sent


__all__ = ["OrderManager", "ReconcileReport", "SubmitResult"]
