"""Order levels, chart drags and day stats on both brokers (projectx_broker.py, sim/broker.py)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from ilqs.broker.projectx_broker import ProjectXBroker, session_start
from ilqs.core.errors import IlqsError
from ilqs.core.models import BracketOrder, Side
from ilqs.sim.broker import SimBroker

CONTRACT = "CON.F.US.MNQ.H25"


def order(cid: str = "c-1", side: Side = Side.BUY) -> BracketOrder:
    buy = side is Side.BUY
    return BracketOrder(
        client_id=cid,
        side=side,
        qty=1,
        price=20_000.0,
        stop_loss=19_990.0 if buy else 20_010.0,
        take_profit=20_020.0 if buy else 19_980.0,
    )


@pytest.fixture
def broker(make_client):
    b = ProjectXBroker(make_client(allow_execution=True), "11")
    yield b
    b.bridge.close()


def row(oid: int, typ: int, side: int, price: float, tag: str | None = None) -> dict:
    key = "stopPrice" if typ == 4 else "limitPrice"
    return {
        "id": oid,
        "contractId": CONTRACT,
        "type": typ,
        "side": side,
        "size": 1,
        key: price,
        "customTag": tag,
    }


def test_pending_entry_shows_its_implied_stop_and_target(broker, gateway):
    broker.submit(order())
    gateway.orders = [row(101, 1, 0, 20_000.0, "c-1")]
    broker._invalidate()
    lines = {(ln.kind, ln.order_id): ln.price for ln in broker.order_lines()}
    assert lines == {("entry", "101"): 20_000.0, ("stop", ""): 19_990.0, ("target", ""): 20_020.0}


def test_legs_of_an_open_long_are_its_stop_and_target(broker, gateway):
    gateway.positions = [{"contractId": CONTRACT, "size": 1, "averagePrice": 20_000.0, "type": 1}]
    gateway.orders = [row(201, 4, 1, 19_990.0), row(202, 1, 1, 20_020.0)]
    kinds = {ln.order_id: ln.kind for ln in broker.order_lines()}
    assert kinds == {"201": "stop", "202": "target"}


def test_dragging_a_stop_modifies_its_stop_price(broker, gateway):
    gateway.positions = [{"contractId": CONTRACT, "size": 1, "averagePrice": 20_000.0, "type": 1}]
    gateway.orders = [row(201, 4, 1, 19_990.0)]
    broker.modify_line("201", 19_995.1)
    body = next(b for p, b, _ in gateway.calls if p == "/api/Order/modify")
    assert body == {"accountId": 11, "orderId": 201, "stopPrice": 19_995.0}


def test_modify_of_an_unknown_order_fails(broker):
    with pytest.raises(IlqsError):
        broker.modify_line("999", 1.0)


def test_day_stats_sum_closed_legs_and_all_fees(broker, gateway):
    gateway.trades = [
        {"profitAndLoss": None, "fees": 0.37},
        {"profitAndLoss": 25.0, "fees": 0.37},
        {"profitAndLoss": -10.0, "fees": 0.37, "voided": False},
        {"profitAndLoss": 99.0, "fees": 1.0, "voided": True},
    ]
    s = broker.day_stats()
    assert (s.realized_pnl_usd, round(s.fees_usd, 2), s.trades) == (15.0, 1.11, 2)


def test_session_starts_at_five_pm_central_the_evening_before():
    morning = datetime(2026, 12, 2, 15, 0, tzinfo=UTC)  # 09:00 CT
    evening = datetime(2026, 12, 3, 0, 30, tzinfo=UTC)  # 18:30 CT on Dec 2
    assert session_start(morning) == datetime(2026, 12, 1, 23, 0, tzinfo=UTC)
    assert session_start(evening) == datetime(2026, 12, 2, 23, 0, tzinfo=UTC)


def test_sim_lines_move_and_stay_a_valid_bracket():
    sim = SimBroker()
    sim.submit(order())
    assert {ln.kind for ln in sim.order_lines()} == {"entry", "stop", "target"}
    sim.modify_line("c-1:stop", 19_995.0)
    assert sim.working_orders()[0].stop_loss == 19_995.0
    with pytest.raises(IlqsError):
        sim.modify_line("c-1:stop", 20_005.0)  # above a long entry
