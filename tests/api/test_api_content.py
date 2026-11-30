"""Content routes (src/ilqs/api/routes/content.py) and model settings."""

from __future__ import annotations

import json


def test_strategies_list_carries_spec_and_yaml(client):
    docs = client.get("/strategies").json()["strategies"]
    names = {d["spec"]["name"] for d in docs}
    assert "trend_pullback" in names
    assert all(f"name: {d['spec']['name']}" in d["yaml"] for d in docs)


def test_confirm_saves_the_yaml_the_human_edited(client, settings):
    doc = client.get("/strategies/trend_pullback").json()
    edited = doc["yaml"].replace("name: trend_pullback", "name: my_pullback")
    res = client.post("/strategies", json={"yaml": edited, "spec": doc["spec"]}).json()
    assert res["ok"] is True
    assert res["name"] == "my_pullback"
    assert (settings.strategies_dir / "my_pullback.yml").exists()


def test_invalid_strategy_expression_is_rejected(client, settings):
    spec = client.get("/strategies/trend_pullback").json()["spec"]
    spec = {**spec, "name": "evil", "entry": {**spec["entry"], "when": "__import__('os')"}}
    res = client.post("/strategies", json={"spec": spec})
    assert res.status_code == 422
    assert not (settings.strategies_dir / "evil.yml").exists()


def test_unknown_strategy_is_404(client):
    assert client.get("/strategies/nope").status_code == 404


def test_results_list_and_read(client, settings):
    (settings.results_dir / "smoke.json").write_text(json.dumps({"name": "smoke", "tests": []}))
    assert client.get("/results").json() == {"results": ["smoke"]}
    assert client.get("/results/smoke").json()["name"] == "smoke"
    assert client.get("/results/other").status_code == 404


def test_label_save_rejects_out_of_range_scores(client, settings):
    row = {
        "trade_id": "r1",
        "setup_read": 9,
        "execution": 3,
        "rule_adherence": 3,
        "lesson_quality": 3,
        "overall": 3,
        "note": "",
    }
    res = client.post("/labels/review_scores", json={"row": row})
    assert res.status_code == 422
    assert not (settings.labels_dir / "review_scores.csv").exists()


def test_label_export_writes_the_summary(client, settings):
    res = client.post("/labels/export").json()
    assert res["ok"] is True
    assert (settings.results_dir / "labels_summary.json").exists()


def test_rubric_and_notes_are_served(client):
    dims = client.get("/rubric").json()["dimensions"]
    assert [d["key"] for d in dims][:1] == ["setup_read"]
    assert len(client.get("/notes").json()["notes"]) > 0


def test_offline_switch_flips_settings(client):
    ctx = client.app.state.ctx
    assert client.post("/settings/models", json={"offline": True}).json()["offline"] is True
    assert ctx.services.settings.offline is True
    assert client.post("/settings/offline", json={"enabled": False}).json() == {"enabled": False}
    assert ctx.services.settings.offline is False


def test_added_model_is_listed_and_can_be_made_active(client, settings):
    body = {
        "add": {
            "name": "local",
            "kind": "ollama",
            "base_url": "http://localhost:11434/v1",
            "model": "llama3",
        },
        "active": "local",
    }
    out = client.post("/settings/models", json=body).json()
    local = next(m for m in out["models"] if m["name"] == "local")
    assert local["kind"] == "openai_compat"
    assert local["base_url"] == "http://localhost:11434/v1"
    assert out["active"] == "local"
    assert (settings.cache_dir / "models.json").exists()


def test_unknown_active_model_is_refused(client):
    res = client.post("/settings/models", json={"active": "nope"})
    assert res.status_code == 400
    assert client.get("/settings/models").json()["active"] == "claude"
