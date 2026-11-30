"""The app's assistant tools are wired to real backends: indicators and the notes index."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from ilqs.api.testing import offline_app
from ilqs.llm.base import FakeProvider


def one_tool_turn(settings, tool: str, args: dict) -> dict:
    """Run one chat turn in which the scripted model calls ``tool`` once."""
    script = [json.dumps({"tool": tool, "args": args}), json.dumps({"final": "done"})]
    app = offline_app(settings, chat_provider=FakeProvider(scripted={"text": script}))
    with TestClient(app) as client:
        turn = client.post("/chat", json={"text": f"please run {tool}"}).json()
    (call,) = turn["tool_calls"]
    assert call["name"] == tool
    return call


def test_get_indicators_returns_backward_features_from_the_desk_bars(settings) -> None:
    end = "2025-03-14T16:00:00Z"  # 11:00 CT, 150 synthetic RTH bars after the open
    call = one_tool_turn(settings, "get_indicators", {"end": end, "lookback_minutes": 120})
    assert call["ok"] is True, call["error"]
    out = call["output"]
    assert out["as_of"] < end
    assert out["bars_used"] == 120
    ind = out["indicators"]
    assert {"ema20", "atr14", "vwap", "rsi14"} <= set(ind)
    assert ind["close"] == out["last_close"]


def test_search_notes_answers_from_the_research_notes(settings) -> None:
    call = one_tool_turn(settings, "search_notes", {"query": "opening range breakout", "k": 3})
    assert call["ok"] is True, call["error"]
    hits = call["output"]["hits"]
    assert 1 <= len(hits) <= 3
    notes = {p.stem for p in settings.notes_dir.glob("*.md")}
    assert all(h["note_id"] in notes for h in hits)
    assert (settings.cache_dir / "rag").is_dir()
