"""Order manager (src/ilqs/broker/order_manager.py) over the sim broker."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ilqs.broker.account_guard import ExecutionGate
from ilqs.broker.events import EventLog
from ilqs.broker.order_manager import OrderManager
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import AccountInfo, AccountKind, Bar, BracketOrder, Side
from ilqs.sim import SimBroker


def order(cid: str = "c-1") -> BracketOrder:
    return BracketOrder(
        client_id=cid,
        side=Side.BUY,
        qty=1,
        price=20_000.0,
        stop_loss=19_990.0,
        take_profit=20_020.0,
    )


class LfaSim(SimBroker):
    """Sim broker that reports a live funded account."""

    def account(self) -> AccountInfo:
        return AccountInfo(
            account_id="9", name="LFA", kind=AccountKind.LIVE_FUNDED, balance=0.0, can_trade=True
        )


class RejectOnceSim(SimBroker):
    """Sim broker whose first submit is rejected, as a gateway might under load."""

    def __init__(self) -> None:
        super().__init__()
        self.rejected = 0

    def submit(self, order: BracketOrder) -> str:
        if not self.rejected:
            self.rejected += 1
            raise IlqsError(ErrorCode.E_BROKER_REJECT, "busy")
        return super().submit(order)


def manager(
    broker: SimBroker | None = None, live: bool = False, allow: bool = False
) -> OrderManager:
    return OrderManager(broker or SimBroker(), ExecutionGate(allow, live), EventLog())


def test_same_client_id_twice_places_one_order():
    om = manager()
    first = om.submit(order())
    second = om.submit(order())
    assert not first.duplicate
    assert second.duplicate
    assert second.broker_order_id == first.broker_order_id
    assert len(om.broker.working_orders()) == 1
    assert [e.event for e in om.events.events] == ["order_submitted", "duplicate_ignored"]


def test_live_venue_without_switch_blocks_and_logs():
    broker = SimBroker()
    om = manager(broker, live=True, allow=False)
    with pytest.raises(IlqsError) as e:
        om.submit(order())
    assert e.value.code is ErrorCode.E_EXECUTION_DISABLED
    assert broker.working_orders() == []
    assert om.events.named("blocked")[0].payload["action"] == "submit"
    assert not om.was_sent("c-1")


def test_live_funded_account_is_refused_on_paper_too():
    broker = LfaSim()
    with pytest.raises(IlqsError) as e:
        manager(broker).submit(order())
    assert e.value.code is ErrorCode.E_ACCOUNT_FORBIDDEN
    assert broker.working_orders() == []


def test_cancel_all_and_flatten_are_logged():
    om = manager()
    om.submit(order("a"))
    om.submit(order("b"))
    assert om.cancel_all() == 2
    assert om.flatten() == []
    names = [e.event for e in om.events.events]
    assert names[-2:] == ["cancel_all", "flatten"]
    assert om.events.named("cancel_all")[0].payload["cancelled"] == 2


def test_reconcile_reports_broker_truth_and_keeps_idempotency():
    om = manager()
    om.submit(order("a"))
    om.submit(order("b"))
    om.broker.cancel("a")  # the broker dropped "a" while we were disconnected
    report = om.reconcile()
    assert report.working == ["b"]
    assert report.dropped == ["a"]
    assert om.submit(order("a")).duplicate  # a reconnect never re-sends an old id
    assert om.events.named("reconciled")[0].payload["working"] == ["b"]


def test_reconcile_adopts_orders_working_at_the_broker():
    broker = SimBroker()
    broker.submit(order("x"))  # placed by a previous process
    om = manager(broker)
    om.reconcile()
    assert om.submit(order("x")).duplicate


def test_cancel_all_and_flatten_are_refused_on_a_live_funded_account():
    om = manager(LfaSim())
    for action in (om.cancel_all, om.flatten):
        with pytest.raises(IlqsError) as e:
            action()
        assert e.value.code is ErrorCode.E_ACCOUNT_FORBIDDEN
    assert [e.payload["action"] for e in om.events.named("blocked")] == ["cancel_all", "flatten"]


def test_rejected_submit_is_not_remembered_so_a_retry_sends():
    broker = RejectOnceSim()
    om = manager(broker)
    with pytest.raises(IlqsError) as e:
        om.submit(order())
    assert e.value.code is ErrorCode.E_BROKER_REJECT
    assert not om.was_sent("c-1")
    assert om.events.named("rejected")[0].payload["client_id"] == "c-1"
    retry = om.submit(order())
    assert not retry.duplicate
    assert [o.client_id for o in broker.working_orders()] == ["c-1"]


def test_reconcile_reports_the_broker_position():
    broker = SimBroker()
    om = manager(broker)
    om.submit(order("a"))  # buy limit 20 000
    # the next bar trades through the limit: filled at 20 000, protective legs untouched
    broker.on_bar(
        Bar(ts=datetime(2025, 3, 14, 15, 0, tzinfo=UTC), o=20_004, h=20_006, l=19_998, c=20_003)
    )
    report = om.reconcile()
    assert (report.position_qty, report.position_avg) == (1, 20_000.0)
    assert report.working == ["a"]
    assert om.events.named("reconciled")[0].payload["position_qty"] == 1
