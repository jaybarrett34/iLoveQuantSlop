"""Order manager (src/ilqs/broker/order_manager.py) over the sim broker."""

from __future__ import annotations

import pytest

from ilqs.broker.account_guard import ExecutionGate
from ilqs.broker.events import EventLog
from ilqs.broker.order_manager import OrderManager
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import AccountInfo, AccountKind, BracketOrder, Side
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
