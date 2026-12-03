"""Desk routes (src/ilqs/api/routes/desk.py and src/ilqs/api/desk.py)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any


def ticket(client, offset_pts: float = 0.0, **over: Any) -> dict[str, Any]:
    """A buy limit at the last price (plus offset), 10 point stop, 20 point target."""
    last = client.get("/state").json()["last_price"]
    price = last + offset_pts
    return {
        "side": "buy",
        "qty": 1,
        "price": price,
        "stop_loss": price - 10,
        "take_profit": price + 20,
        **over,
    }


def test_health_reports_offline_components(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["provider"] == "fake"
    assert body["live_broker"] is False
    assert body["components"]["broker"] == "SimBroker"
    assert body["components"]["bars"] == "SyntheticBarSource"


def test_state_has_price_and_a_practice_account(client):
    state = client.get("/state").json()
    assert state["last_price"] is not None
    assert state["account"]["kind"] == "practice"
    assert state["auto_approve"] is False


def test_bars_end_at_desk_time_and_resample_to_five_minutes(client):
    one = client.get("/bars", params={"limit": 30}).json()["bars"]
    five = client.get("/bars", params={"timeframe": "5m", "limit": 6}).json()["bars"]
    assert len(one) == 30
    assert one[-1]["c"] == client.get("/state").json()["last_price"]
    assert len(five) == 6
    assert all(
        b["ts"][14:16] in {"30", "35", "40", "45", "50", "55", "00", "05", "10", "15", "20", "25"}
        for b in five
    )
    assert five[-1]["c"] == one[-1]["c"]


def test_draft_is_checked_but_not_sent(client, desk):
    view = client.post("/orders/draft", json=ticket(client)).json()
    assert view["type"] == "ticket"
    assert view["verdict"]["passed"] is True
    assert view["submitted"] is None
    assert desk.broker.working_orders() == []


def test_approve_sends_once_even_when_clicked_twice(client, desk):
    cid = client.post("/orders/draft", json=ticket(client)).json()["ticket"]["client_id"]
    first = client.post("/orders/approve", json={"client_id": cid}).json()
    second = client.post("/orders/approve", json={"client_id": cid}).json()
    assert first["accepted"] is True
    assert second["submitted"]["duplicate"] is True
    assert [o.client_id for o in desk.broker.working_orders()] == [cid]
    assert [o["client_id"] for o in first["state"]["working"]] == [cid]


def test_approve_refuses_a_limit_far_from_the_market(client, desk):
    cid = client.post("/orders/draft", json=ticket(client, offset_pts=-200)).json()["ticket"][
        "client_id"
    ]
    res = client.post("/orders/approve", json={"client_id": cid})
    assert res.status_code == 200
    assert res.json()["accepted"] is False
    assert res.json()["error_code"] == "E_GUARDRAIL_BLOCK"
    assert desk.broker.working_orders() == []


def test_approve_unknown_ticket_is_404(client):
    res = client.post("/orders/approve", json={"client_id": "nope"})
    assert res.status_code == 404
    assert res.json()["error_code"] == "E_DATA_MISSING"


def test_approve_accepts_the_ticket_the_app_holds(client, desk):
    t = {**ticket(client), "client_id": "app-1"}
    res = client.post("/orders/approve", json={"client_id": "app-1", "ticket": t}).json()
    assert res["accepted"] is True
    assert desk.orders.was_sent("app-1")


def test_rejected_ticket_cannot_be_approved(client):
    cid = client.post("/orders/draft", json=ticket(client)).json()["ticket"]["client_id"]
    client.post("/orders/reject", json={"client_id": cid})
    assert client.post("/orders/approve", json={"client_id": cid}).status_code == 404


def fit_calibrator(settings, high: bool) -> None:
    """Save a fitted assistant calibrator: stated 0.9 maps high (hits) or low (misses)."""
    from ilqs.api.context import CALIBRATOR_NAME
    from ilqs.llm.calibration import IsotonicCalibrator, calibration_path

    hits = [0, 0, 1, 1] if high else [1, 1, 0, 0]
    IsotonicCalibrator().fit([0.1, 0.2, 0.8, 0.9], hits).save(
        calibration_path(settings, CALIBRATOR_NAME)
    )


def calibrated_client(settings, high: bool):
    from fastapi.testclient import TestClient

    from ilqs.api.testing import offline_app

    fit_calibrator(settings, high)
    return TestClient(offline_app(settings))


def test_auto_approve_without_a_calibrator_never_sends(client, desk):
    client.post("/settings/auto_approve", json={"enabled": True})
    view = client.post(
        "/orders/draft", json=ticket(client, source="ai_approved", confidence=0.95)
    ).json()
    assert view["calibration"] == "identity"
    assert view["calibrated_confidence"] == 0.95
    assert view["submitted"] is None
    assert desk.broker.working_orders() == []


def test_client_supplied_calibrated_confidence_cannot_auto_approve(client, desk):
    client.post("/settings/auto_approve", json={"enabled": True})
    view = client.post(
        "/orders/draft", json=ticket(client, source="ai_approved", calibrated_confidence=0.99)
    ).json()
    assert view["calibrated_confidence"] is None
    assert view["submitted"] is None
    assert desk.broker.working_orders() == []


def test_server_calibrator_overrides_a_high_client_value(settings):
    with calibrated_client(settings, high=False) as c:
        c.post("/settings/auto_approve", json={"enabled": True})
        view = c.post(
            "/orders/draft", json=ticket(c, confidence=0.9, calibrated_confidence=0.99)
        ).json()
        assert view["calibration"] == "isotonic"
        assert view["calibrated_confidence"] < 0.6
        assert view["submitted"] is None
        assert c.app.state.ctx.desk.broker.working_orders() == []


def test_auto_approve_releases_a_ticket_the_server_calibrated_high(settings):
    with calibrated_client(settings, high=True) as c:
        state = c.post("/settings/auto_approve", json={"enabled": True}).json()
        assert state["auto_approve"] is True
        view = c.post("/orders/draft", json=ticket(c, confidence=0.9)).json()
        assert view["calibration"] == "isotonic"
        assert view["submitted"]["source"] == "ai_auto"
        assert c.get("/state").json()["auto_approved_today"] == 1
        assert len(c.app.state.ctx.desk.broker.working_orders()) == 1


def test_malformed_bracket_is_a_conflict(client):
    bad = ticket(client)
    bad["stop_loss"], bad["take_profit"] = bad["take_profit"], bad["stop_loss"]
    res = client.post("/orders/draft", json=bad)
    assert res.status_code == 409
    assert res.json()["error_code"] == "E_GUARDRAIL_BLOCK"


def test_desk_actions_are_logged_to_the_run_folder(client, settings):
    client.post("/orders/draft", json=ticket(client))
    runs = list(settings.artifacts_dir.glob("*-desk/events.jsonl"))
    assert len(runs) == 1
    text = runs[0].read_text()
    assert '"event": "ticket_drafted"' in text
    assert '"event": "guardrail"' in text


def test_market_socket_sends_state_then_each_bar_with_state(settings):
    from fastapi.testclient import TestClient

    from ilqs.api.fallbacks.market import SyntheticBarSource, SyntheticMarketFeed
    from ilqs.api.testing import offline_app

    async def no_sleep(_: float) -> None:
        return None

    feed = SyntheticMarketFeed(SyntheticBarSource(), sleep=no_sleep, max_bars=2)
    with (
        TestClient(offline_app(settings, market=feed)) as c,
        c.websocket_connect("/ws/market") as ws,
    ):
        kinds = [ws.receive_json()["type"] for _ in range(5)]
        assert kinds == ["state", "bar", "state", "bar", "state"]
        second = feed.source.bars(feed.start, feed.start + timedelta(minutes=2))[-1]
        assert c.get("/state").json()["last_price"] == second.c


def test_fake_mode_comes_from_settings_not_the_environment(settings, monkeypatch):
    from ilqs.api.services import build_services

    monkeypatch.setenv("ILQS_PROVIDER", "fake")
    settings.provider = "claude"
    assert build_services(settings).fake is False
    monkeypatch.delenv("ILQS_PROVIDER")
    settings.provider = "fake"
    assert build_services(settings).fake is True


def test_a_ticket_moved_on_the_chart_is_sent_as_moved(client, desk):
    t = client.post("/orders/draft", json=ticket(client)).json()["ticket"]
    moved = {**t, "stop_loss": t["stop_loss"] + 2}
    res = client.post("/orders/approve", json={"client_id": t["client_id"], "ticket": moved})
    assert res.json()["accepted"] is True
    sent = desk.broker.working_orders()[0]
    assert sent.stop_loss == moved["stop_loss"]


def test_state_carries_levels_and_day_stats(client):
    cid = client.post("/orders/draft", json=ticket(client)).json()["ticket"]["client_id"]
    state = client.post("/orders/approve", json={"client_id": cid}).json()["state"]
    kinds = sorted(ln["kind"] for ln in state["lines"])
    assert kinds == ["entry", "stop", "target"]
    assert state["unrealized_pnl_usd"] == 0.0
    assert state["trades_today"] == 0


def test_dragging_a_working_stop_moves_it(client, desk):
    cid = client.post("/orders/draft", json=ticket(client)).json()["ticket"]["client_id"]
    client.post("/orders/approve", json={"client_id": cid})
    stop = desk.broker.working_orders()[0].stop_loss
    state = client.post(
        "/orders/modify", json={"order_id": f"{cid}:stop", "price": stop + 1.1}
    ).json()
    lines = {ln["kind"]: ln["price"] for ln in state["lines"]}
    assert lines["stop"] == stop + 1.0


def test_modify_of_an_unknown_order_is_an_error(client):
    r = client.post("/orders/modify", json={"order_id": "nope:stop", "price": 1.0})
    assert r.status_code >= 400


def test_forming_bar_makes_the_last_price_live(desk):
    desk.prime()
    last = desk.bars[-1]
    forming = last.model_copy(update={"ts": last.ts + timedelta(minutes=1), "c": last.c + 3})
    desk.on_tick(forming)
    assert desk.last_price == last.c + 3
    desk.on_bar(forming)
    assert desk.last_price == forming.c
