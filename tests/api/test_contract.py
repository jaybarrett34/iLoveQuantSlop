"""The wire contract: ``ilqs.api.schemas`` is the one source, routes use it, the app copy fits."""

from __future__ import annotations

import json
from typing import Any

from fastapi.routing import APIRoute
from pydantic import BaseModel

from ilqs.api.contract import CONTRACT_PATH, contract, render
from ilqs.api.schemas import (
    REQUEST_MODELS,
    RESPONSE_MODELS,
    UI_ACTION,
    BacktestStartPayload,
    MarketMessage,
)

FREE_FORM = {"/results/{name}"}  # a results/<name>.json document as the eval runner wrote it


def http_routes(client) -> list[APIRoute]:
    """Every HTTP route, looking inside included routers."""
    out: list[APIRoute] = []
    stack = list(client.app.routes)
    while stack:
        r = stack.pop()
        inner = getattr(r, "original_router", None)
        if inner is not None:
            stack.extend(inner.routes)
        elif isinstance(r, APIRoute):
            out.append(r)
    assert len(out) > 20
    return out


def test_every_response_model_dumps_a_json_schema_that_matches_the_app_copy() -> None:
    dumped = {m.__name__: m.model_json_schema(mode="serialization") for m in RESPONSE_MODELS}
    models = contract()["models"]
    for name, schema in dumped.items():
        assert list(schema["properties"]) == models[name]["fields"], name
    assert json.loads(CONTRACT_PATH.read_text(encoding="utf-8")) == contract()
    assert CONTRACT_PATH.read_text(encoding="utf-8") == render(), (
        "app/src/api/contract.json is stale: run python -m ilqs.api.contract"
    )


def test_every_http_route_answers_with_a_contract_model(client) -> None:
    wire = set(RESPONSE_MODELS)
    for route in http_routes(client):
        if route.path in FREE_FORM or route.path.startswith(("/docs", "/openapi", "/redoc")):
            continue
        assert route.response_model in wire, f"{route.path} answers outside the contract"


def test_every_request_body_is_a_contract_model(client) -> None:
    wire = set(REQUEST_MODELS)
    seen = set()
    for route in http_routes(client):
        body = route.body_field
        if body is None:
            continue
        model: Any = body.field_info.annotation
        assert model in wire, f"{route.path} takes a body outside the contract"
        seen.add(model.__name__)
    assert {"ChatRequest", "LabelSaveRequest", "DraftRequest"} <= seen


def test_streamed_messages_match_the_contract(client) -> None:
    rid = client.post("/backtest", json={"strategy": "orb", "date": "2025-03-14"}).json()["run_id"]
    with client.websocket_connect(f"/ws/backtest/{rid}") as ws:
        start = ws.receive_json()
    BacktestStartPayload.model_validate(start["payload"])
    with client.websocket_connect("/ws/market") as ws:
        first = ws.receive_json()
    assert type(_market(first)).__name__ == "StateMessage"


def test_fake_chat_actions_are_contract_ui_actions(client) -> None:
    kinds = []
    for text in ("Replay orb on 2025-03-14", "buy one here", "propose a new strategy"):
        for action in client.post("/chat", json={"text": text}).json()["ui_actions"]:
            kinds.append(type(UI_ACTION.validate_python(action)).__name__)
    assert kinds == ["BacktestAction", "TicketView", "ConfirmStrategyAction"]


def _market(raw: dict[str, Any]) -> BaseModel:
    from pydantic import TypeAdapter

    msg: BaseModel = TypeAdapter(MarketMessage).validate_python(raw)
    return msg
