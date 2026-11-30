"""ILQS_PROVIDER=fake: deterministic chat routing to the desk tools, end to end through /chat."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ilqs.api.testing import offline_app


@pytest.fixture
def fake_client(settings):
    with TestClient(offline_app(settings)) as client:
        yield client


def turn(client, text: str) -> tuple[list[str], list[dict]]:
    body = client.post("/chat", json={"text": text}).json()
    return [t["name"] for t in body["tool_calls"]], body["ui_actions"]


def test_replay_words_replay_prior_data(fake_client) -> None:
    tools, actions = turn(fake_client, "Replay orb on 2025-03-12")
    assert tools == ["replay_strategy"]
    (a,) = actions
    assert (a["type"], a["mode"], a["strategy"], a["date"]) == (
        "backtest",
        "prior_data",
        "orb",
        "2025-03-12",
    )


def test_monte_carlo_words_run_monte_carlo(fake_client) -> None:
    tools, actions = turn(fake_client, "Simulate vwap trend on random sessions")
    assert tools == ["run_monte_carlo"]
    assert [(a["type"], a["mode"], a["strategy"]) for a in actions] == [
        ("backtest", "monte_carlo", "vwap_trend")
    ]


def test_sell_words_draft_a_sell_ticket_that_is_not_sent(fake_client) -> None:
    tools, actions = turn(fake_client, "draft a short here")
    assert tools == ["draft_order"]
    (a,) = actions
    assert a["type"] == "ticket"
    assert a["ticket"]["side"] == "sell"
    assert a["ticket"]["stop_loss"] > a["ticket"]["price"] > a["ticket"]["take_profit"]
    assert a["submitted"] is None


def test_propose_opens_the_confirm_window_without_saving(fake_client, settings) -> None:
    tools, actions = turn(fake_client, "propose a new strategy for the open")
    assert tools == ["propose_strategy"]
    (a,) = actions
    assert a["type"] == "confirm_strategy"
    assert a["spec"]["name"] == "assistant_orb"
    assert "name: assistant_orb" in a["yaml"]
    assert not (settings.strategies_dir / "assistant_orb.yml").exists()


def test_chit_chat_calls_no_tool(fake_client) -> None:
    assert turn(fake_client, "how are you today") == ([], [])


def test_redrafting_after_send_and_cancel_is_a_new_ticket(fake_client) -> None:
    _, (first,) = turn(fake_client, "draft a short here")
    cid = first["ticket"]["client_id"]
    sent = fake_client.post("/orders/approve", json={"client_id": cid}).json()
    assert sent["accepted"] is True
    retry = fake_client.post("/orders/approve", json={"client_id": cid}).json()
    assert retry["submitted"]["duplicate"] is True
    fake_client.post("/orders/cancel_all")
    _, (second,) = turn(fake_client, "draft a short here")
    assert second["type"] == "ticket"
    assert second["ticket"]["price"] == first["ticket"]["price"]
    assert second["ticket"]["client_id"] != cid


def test_a_ticket_error_names_its_code_once(fake_client) -> None:
    _, (first,) = turn(fake_client, "draft a short here")
    fake_client.post("/orders/approve", json={"client_id": first["ticket"]["client_id"]})
    ctx = fake_client.app.state.ctx
    (err,) = ctx.resolve_actions([{"type": "ticket", "ticket": first["ticket"]}])
    assert err["type"] == "error"
    assert err["error_code"] == "E_DUPLICATE_ORDER"
    assert "E_DUPLICATE_ORDER" not in err["message"]
