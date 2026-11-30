"""The API end to end: fake model, synthetic bars, sim broker, real tools and guardrail."""

from __future__ import annotations

import csv
import json

from starlette.websockets import WebSocketDisconnect

REPLAY_CALL = json.dumps(
    {"tool": "replay_strategy", "args": {"strategy": "trend_pullback", "date": "2025-03-14"}}
)
FINAL = json.dumps({"final": "Replayed trend_pullback on 2025-03-14."})


def stream(client, run_id: str) -> list[dict]:
    out: list[dict] = []
    with client.websocket_connect(f"/ws/backtest/{run_id}") as ws:
        while True:
            try:
                out.append(ws.receive_json())
            except WebSocketDisconnect:
                return out


def test_health_ok(make_client):
    res = make_client().get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_chat_turn_runs_a_tool_and_its_run_streams(make_client, settings):
    client = make_client([REPLAY_CALL, FINAL])
    turn = client.post(
        "/chat",
        json={"text": "Replay trend_pullback on 2025-03-14", "history": [], "view": "backtest"},
    ).json()
    assert [t["name"] for t in turn["tool_calls"]] == ["replay_strategy"]
    assert turn["tool_calls"][0]["ok"] is True
    action = next(a for a in turn["ui_actions"] if a["type"] == "backtest")
    assert action["mode"] == "prior_data"
    events = stream(client, action["run_id"])
    assert events[-1]["kind"] == "summary"
    assert all(e["run_id"] == action["run_id"] for e in events)
    assert (settings.artifacts_dir / action["run_id"] / "events.jsonl").exists()


def test_backtest_stream_completes_with_a_summary(make_client):
    client = make_client()
    rid = client.post(
        "/backtest",
        json={"strategy": "trend_pullback", "mode": "monte_carlo", "runs": 10, "seed": 7},
    ).json()["run_id"]
    events = stream(client, rid)
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "start"
    assert kinds[-1] == "summary"
    assert kinds.count("summary") == 1
    assert events[-1]["payload"]["runs"] == 10


def draft_payload(client) -> dict:
    last = client.get("/state").json()["last_price"]
    return {
        "side": "buy",
        "qty": 1,
        "price": last,
        "stop_loss": last - 10,
        "take_profit": last + 20,
        "source": "ai_approved",
    }


def test_order_draft_then_approve_reaches_the_broker(make_client):
    client = make_client()
    broker = client.app.state.ctx.services.broker
    view = client.post("/orders/draft", json=draft_payload(client)).json()
    cid = view["ticket"]["client_id"]
    assert broker.working_orders() == []
    res = client.post("/orders/approve", json={"client_id": cid, "ticket": view["ticket"]}).json()
    assert res["accepted"] is True
    assert res["submitted"]["source"] == "ai_approved"
    assert [o.client_id for o in broker.working_orders()] == [cid]
    assert [o["client_id"] for o in client.get("/state").json()["working"]] == [cid]


def test_cancel_all_then_flatten_leave_the_desk_flat(make_client):
    client = make_client()
    for _ in range(2):
        cid = client.post("/orders/draft", json=draft_payload(client)).json()["ticket"]["client_id"]
        client.post("/orders/approve", json={"client_id": cid})
    assert len(client.get("/state").json()["working"]) == 2
    cancelled = client.post("/orders/cancel_all").json()
    assert cancelled["cancelled"] == 2
    assert cancelled["working"] == []
    flat = client.post("/orders/flatten").json()
    assert flat["position_qty"] == 0
    assert flat["working"] == []


def score(trade_id: str) -> dict:
    return {
        "trade_id": trade_id,
        "setup_read": 4,
        "execution": 3,
        "rule_adherence": 5,
        "lesson_quality": 2,
        "overall": 4,
        "note": "multi\nline note",
    }


def test_label_save_writes_exactly_one_sorted_row(make_client, settings):
    client = make_client()
    path = settings.labels_dir / "review_scores.csv"
    res = client.post("/labels/review_scores", json={"row": score("r-2")}).json()
    assert res["rows"] == 1
    raw = path.read_bytes()
    assert b"\r\n" not in raw
    assert raw.decode().count("\n") == 2  # header plus one row
    client.post("/labels/review_scores", json=score("r-1"))
    client.post("/labels/review_scores", json={**score("r-2"), "overall": 2})  # replace, not add
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["review_id"] for r in rows] == ["r-1", "r-2"]
    assert rows[1]["overall"] == "2"
    assert rows[1]["note"] == "multi line note"
    view = client.get("/labels/review_scores").json()
    assert [r["trade_id"] for r in view["rows"]] == ["r-1", "r-2"]


def test_fake_mode_suggested_prompts_call_their_tools(settings):
    """With no scripted model, ILQS_PROVIDER=fake still runs replay, Monte Carlo and drafting."""
    from fastapi.testclient import TestClient

    from ilqs.api.testing import offline_app

    with TestClient(offline_app(settings)) as client:
        seen = {}
        for text in ("Replay a strategy", "Run Monte Carlo", "Draft a buy order"):
            turn = client.post("/chat", json={"text": text}).json()
            seen[text] = (
                [t["name"] for t in turn["tool_calls"]],
                [a["type"] for a in turn["ui_actions"]],
            )
        ticket = next(a for a in turn["ui_actions"] if a["type"] == "ticket")
    assert seen == {
        "Replay a strategy": (["replay_strategy"], ["backtest"]),
        "Run Monte Carlo": (["run_monte_carlo"], ["backtest"]),
        "Draft a buy order": (["draft_order"], ["ticket"]),
    }
    assert ticket["verdict"]["passed"] is True
    assert ticket["submitted"] is None
