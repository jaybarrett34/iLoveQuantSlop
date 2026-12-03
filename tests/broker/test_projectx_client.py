"""Async ProjectX REST client (src/ilqs/broker/projectx.py) against a fake gateway."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import BracketOrder, Side

T0 = datetime(2025, 3, 14, 14, 30, tzinfo=UTC)


def bracket(side: Side = Side.BUY, cid: str = "c-1") -> BracketOrder:
    if side is Side.BUY:
        return BracketOrder(
            client_id=cid,
            side=side,
            qty=2,
            price=20_000.0,
            stop_loss=19_990.0,
            take_profit=20_020.0,
        )
    return BracketOrder(
        client_id=cid, side=side, qty=2, price=20_000.0, stop_loss=20_010.0, take_profit=19_980.0
    )


def test_login_sends_credentials_and_uses_bearer_token(make_client, gateway):
    client = make_client()
    asyncio.run(client.accounts())
    (login_path, login_body, login_auth), (acct_path, _, acct_auth) = gateway.calls
    assert login_path == "/api/Auth/loginKey"
    assert login_body == {"userName": "trader", "apiKey": "secret-key"}
    assert login_auth is None
    assert acct_path == "/api/Account/search"
    assert acct_auth == "Bearer tok-1"


def test_unauthorized_triggers_one_relogin_and_retry(make_client, gateway):
    client = make_client()
    gateway.script("/api/Account/search", (401, {}))
    rows = asyncio.run(client.accounts())
    assert len(rows) == 2
    assert gateway.paths().count("/api/Auth/loginKey") == 2
    assert gateway.calls[-1][2] == "Bearer tok-2"


def test_repeated_unauthorized_raises_disconnected(make_client, gateway):
    client = make_client()
    gateway.script("/api/Account/search", (401, {}), (401, {}))
    with pytest.raises(IlqsError) as e:
        asyncio.run(client.accounts())
    assert e.value.code is ErrorCode.E_BROKER_DISCONNECTED


def test_rate_limited_response_backs_off_by_retry_after(make_client, gateway, clock):
    client = make_client()
    gateway.script("/api/Account/search", (429, {"_headers": {"Retry-After": "3"}}))
    asyncio.run(client.accounts())
    assert 3.0 in clock.slept
    assert gateway.paths().count("/api/Account/search") == 2


def test_api_failure_flag_becomes_broker_reject(make_client, gateway):
    client = make_client()
    gateway.script(
        "/api/Contract/search", (200, {"success": False, "errorCode": 7, "errorMessage": "nope"})
    )
    with pytest.raises(IlqsError) as e:
        asyncio.run(client.search_contracts("MNQ"))
    assert e.value.code is ErrorCode.E_BROKER_REJECT
    assert "nope" in e.value.message


def test_bad_login_is_a_config_error(make_client, gateway):
    client = make_client()
    gateway.script("/api/Auth/loginKey", (200, {"success": False, "errorCode": 3}))
    with pytest.raises(IlqsError) as e:
        asyncio.run(client.login())
    assert e.value.code is ErrorCode.E_CONFIG


def test_order_methods_refuse_without_execution_switch(make_client, gateway):
    client = make_client(allow_execution=False)
    with pytest.raises(IlqsError) as e:
        asyncio.run(client.place_bracket("11", "CON.F.US.MNQ.H25", bracket()))
    assert e.value.code is ErrorCode.E_EXECUTION_DISABLED
    assert "/api/Order/place" not in gateway.paths()
    for call in (client.cancel_order("11", "5"), client.close_position("11", "X")):
        with pytest.raises(IlqsError):
            asyncio.run(call)
    assert gateway.calls == []


def test_buy_bracket_body_has_negative_stop_ticks(make_client):
    body = make_client().bracket_body("11", "CON.F.US.MNQ.H25", bracket(Side.BUY))
    assert body["side"] == 0
    assert body["type"] == 1
    assert body["limitPrice"] == 20_000.0
    assert body["stopLossBracket"] == {"ticks": -40, "type": 4}
    assert body["takeProfitBracket"] == {"ticks": 80, "type": 1}
    assert body["customTag"] == "c-1"
    assert body["accountId"] == 11


def test_sell_bracket_body_mirrors_the_tick_signs(make_client):
    body = make_client().bracket_body("11", "CON.F.US.MNQ.H25", bracket(Side.SELL))
    assert body["side"] == 1
    assert body["stopLossBracket"]["ticks"] == 40
    assert body["takeProfitBracket"]["ticks"] == -80


def test_place_bracket_returns_gateway_order_id(make_client, gateway):
    oid = asyncio.run(make_client(allow_execution=True).place_bracket("11", "C", bracket()))
    assert oid == "101"
    assert gateway.orders == [{"id": 101, "customTag": "c-1"}]


def test_retrieve_bars_sorts_drops_bad_rows_and_sends_z_times(make_client, gateway):
    gateway.bars = [
        {"t": "2025-03-14T14:31:00Z", "o": 2, "h": 3, "l": 1, "c": 2, "v": 5},
        {"t": "2025-03-14T14:30:00Z", "o": 1, "h": 2, "l": 1, "c": 2, "v": 5},
        {"t": "2025-03-14T14:32:00Z", "o": 5, "h": 4, "l": 1, "c": 2, "v": 5},  # h < o: invalid
    ]
    bars = asyncio.run(make_client().retrieve_bars("C", T0, T0.replace(minute=40)))
    assert [b.ts.minute for b in bars] == [30, 31]
    body = gateway.calls[-1][1]
    assert body["startTime"] == "2025-03-14T14:30:00Z"
    assert body["endTime"].endswith("Z")


def test_client_limiter_refuses_rather_than_exceeding_bar_rate(make_client, gateway):
    client = make_client(max_wait=1.0)

    async def burst() -> None:
        for _ in range(50):
            await client.retrieve_bars("C", T0, T0)
        await client.retrieve_bars("C", T0, T0)

    with pytest.raises(IlqsError) as e:
        asyncio.run(burst())
    assert e.value.code is ErrorCode.E_BROKER_REJECT
    assert gateway.paths().count("/api/History/retrieveBars") == 50


def test_token_is_refreshed_after_23_hours(make_client, gateway, clock):
    client = make_client()
    asyncio.run(client.accounts())
    clock.t += 23 * 3600
    asyncio.run(client.accounts())
    assert "/api/Auth/validate" in gateway.paths()
    assert gateway.calls[-1][2] == "Bearer tok-2"


def test_position_bracket_rejection_says_how_to_fix_it():
    from ilqs.broker.projectx import gateway_hint

    msg = "Brackets cannot be used with Position Brackets. You must enable Auto OCO Brackets."
    assert "Risk Settings" in gateway_hint(msg)
    assert gateway_hint("other") == "other"
