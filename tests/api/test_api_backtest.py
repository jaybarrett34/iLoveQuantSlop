"""Backtest routes and streams (src/ilqs/api/routes/backtest.py, src/ilqs/api/streams.py)."""

from __future__ import annotations

import json

from starlette.websockets import WebSocketDisconnect

from ilqs.api.streams import bar_delay
from ilqs.core.models import BacktestEvent


def stream(client, run_id: str) -> list[dict]:
    out = []
    with client.websocket_connect(f"/ws/backtest/{run_id}") as ws:
        while True:
            try:
                out.append(ws.receive_json())
            except WebSocketDisconnect:  # the server closes after the last event
                return out


def test_prior_data_run_streams_bars_in_order_then_summary(client):
    started = client.post(
        "/backtest", json={"strategy": "trend_pullback", "date": "2025-03-14"}
    ).json()
    events = stream(client, started["run_id"])
    assert events[0]["kind"] == "start"
    assert events[-1]["kind"] == "summary"
    assert [e["seq"] for e in events] == sorted(e["seq"] for e in events)
    bars = [e["payload"]["ts"] for e in events if e["kind"] == "bar"]
    assert len(bars) == 390
    assert bars == sorted(bars)


def test_run_writes_artifacts(client, settings):
    rid = client.post(
        "/backtest",
        json={"strategy": "trend_pullback", "mode": "monte_carlo", "runs": 5, "seed": 3},
    ).json()["run_id"]
    events = stream(client, rid)
    folder = settings.artifacts_dir / rid
    assert (folder / "config.yaml").exists()
    lines = (folder / "events.jsonl").read_text().splitlines()
    assert len(lines) == len(events)
    assert json.loads((folder / "metrics.json").read_text())["runs"] == 5


def test_unknown_strategy_is_refused_before_a_run_exists(client):
    res = client.post("/backtest", json={"strategy": "nope"})
    assert res.status_code == 404


def test_unknown_run_streams_one_error_event(client):
    events = stream(client, "missing")
    assert [e["kind"] for e in events] == ["error"]
    assert events[0]["payload"]["error_code"] == "E_DATA_MISSING"


def ev(kind: str, seq: int) -> BacktestEvent:
    return BacktestEvent(run_id="r", seq=seq, kind=kind)  # type: ignore[arg-type]


def test_bar_delay_spreads_pace_over_bar_events_only():
    events = [ev("start", 0), *[ev("bar", i) for i in range(1, 5)], ev("summary", 5)]
    assert bar_delay(events, pace_seconds=10.0, speed=1.0) == 2.5
    assert bar_delay(events, pace_seconds=10.0, speed=5.0) == 0.5
    assert bar_delay([ev("summary", 0)], pace_seconds=10.0, speed=1.0) == 0.0
