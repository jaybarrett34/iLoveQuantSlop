"""Chat context, latest-bars fallback and ``/ws/chat`` progress events."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from ilqs.api.chat_context import build, ema, resample
from ilqs.api.desk import DeskFirstBars
from ilqs.api.fallbacks.market import SyntheticBarSource
from ilqs.api.schemas import ChartContext, ChatRequest


def test_ema_needs_enough_values_and_tracks_a_flat_series() -> None:
    assert ema([1.0, 2.0], 3) is None
    assert ema([5.0] * 20, 9) == 5.0


def test_resample_groups_five_minutes(client: TestClient) -> None:
    desk = client.app.state.ctx.desk
    desk.prime()
    bars = list(desk.bars)[:10]
    five = resample(bars, 5)
    assert len(five) in (2, 3)
    assert five[0].h == max(b.h for b in bars if b.ts < five[0].ts + timedelta(minutes=5))


def test_context_carries_clock_bars_emas_and_scope(client: TestClient) -> None:
    c = client.app.state.ctx
    req = ChatRequest(text="hi", scope="journal", chart=ChartContext(timeframe="1m", emas=[9]))
    out = build(c, req)
    assert out["scope"] == "journal"
    assert out["mode"] == "practice"
    assert {"now", "recent_bars"} <= set(out)
    assert "9" in out["emas"]
    assert isinstance(out["journal"], list)


def test_latest_bars_come_from_the_desk_first(client: TestClient) -> None:
    desk = client.app.state.ctx.desk
    desk.prime()
    src = DeskFirstBars(desk, SyntheticBarSource())
    latest = src.latest(5)
    assert [b.ts for b in latest] == [b.ts for b in list(desk.bars)[-5:]]


def test_ws_chat_sends_progress_before_the_reply(client: TestClient) -> None:
    with client.websocket_connect("/ws/chat") as ws:
        ws.send_json({"text": "how are you today"})
        kinds = []
        while True:
            msg = ws.receive_json()
            kinds.append(msg["type"])
            if msg["type"] in ("reply", "error"):
                break
    assert kinds[0] == "progress"
    assert kinds[-1] == "reply"
