"""``POST /reviews/generate`` and ``GET /connections``."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_stub_reviews_fill_the_queue(client: TestClient) -> None:
    r = client.post("/reviews/generate", json={"count": 3, "stub": True, "seed": 7})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["produced_by"] == "stub/template"
    assert 1 <= body["added"] <= 3
    queue = client.get("/reviews/queue").json()["items"]
    assert len(queue) == body["total"] >= body["added"]


def test_connections_never_leak_a_key(client: TestClient) -> None:
    body = client.get("/connections").json()
    assert set(body) == {"projectx", "claude"}
    assert "key" not in str(body["projectx"]).lower().replace("keychain", "")
    assert body["projectx"]["execution_enabled"] is False
