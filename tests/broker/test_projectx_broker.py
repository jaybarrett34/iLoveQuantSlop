"""``BrokerClient`` over ProjectX (src/ilqs/broker/projectx_broker.py), fake gateway only."""

from __future__ import annotations

import pytest

from ilqs.broker.projectx_broker import ProjectXBroker
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.interfaces import BrokerClient
from ilqs.core.models import AccountKind, BracketOrder, Side


def order(cid: str = "c-1") -> BracketOrder:
    return BracketOrder(
        client_id=cid,
        side=Side.BUY,
        qty=1,
        price=20_000.0,
        stop_loss=19_990.0,
        take_profit=20_020.0,
    )


@pytest.fixture
def broker(make_client):
    b = ProjectXBroker(make_client(allow_execution=True), "11")
    yield b
    b.bridge.close()


def test_satisfies_the_broker_protocol(broker):
    assert isinstance(broker, BrokerClient)


def test_account_is_found_by_id_and_classified(broker):
    acct = broker.account()
    assert acct.account_id == "11"
    assert acct.kind is AccountKind.PRACTICE


def test_live_funded_row_is_classified_live(make_client):
    b = ProjectXBroker(make_client(), "LFA-123")
    try:
        assert b.account().kind is AccountKind.LIVE_FUNDED
    finally:
        b.bridge.close()


def test_unknown_account_is_a_config_error(make_client):
    b = ProjectXBroker(make_client(), "nope")
    try:
        with pytest.raises(IlqsError) as e:
            b.account()
        assert e.value.code is ErrorCode.E_CONFIG
    finally:
        b.bridge.close()


def test_resubmit_after_restart_finds_the_working_tag(broker, make_client, gateway):
    broker.submit(order())
    restarted = ProjectXBroker(make_client(allow_execution=True), "11")
    try:
        restarted.submit(order())
    finally:
        restarted.bridge.close()
    assert gateway.paths().count("/api/Order/place") == 1


def test_cancel_all_cancels_each_open_order(broker, gateway):
    broker.submit(order("a"))
    broker.submit(order("b"))
    assert broker.cancel_all() == 2
    assert gateway.orders == []
    assert gateway.paths().count("/api/Order/cancel") == 2


def test_short_position_has_negative_size(broker, gateway):
    gateway.positions = [
        {"contractId": "CON.F.US.MNQ.H25", "size": 2, "averagePrice": 20_010.0, "type": 2}
    ]
    assert broker.position() == (-2, 20_010.0)


def test_flatten_closes_an_open_position(broker, gateway):
    gateway.positions = [
        {"contractId": "CON.F.US.MNQ.H25", "size": 1, "averagePrice": 1.0, "type": 1}
    ]
    broker.flatten()
    assert "/api/Position/closeContract" in gateway.paths()
    assert broker.position() == (0, None)


def test_working_orders_drop_tags_no_longer_at_the_broker(broker, gateway):
    broker.submit(order("a"))
    gateway.orders.clear()
    assert broker.working_orders() == []
