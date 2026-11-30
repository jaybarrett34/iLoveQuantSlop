"""ToolRegistry: published schemas and argument validation."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict, Field

from ilqs.core.errors import ErrorCode
from ilqs.tools.catalog import TOOL_NAMES, build_registry
from ilqs.tools.registry import Tool, ToolRegistry

PRD_TOOLS = {
    "get_bars",
    "get_indicators",
    "list_strategies",
    "get_strategy",
    "propose_strategy",
    "save_strategy",
    "replay_strategy",
    "run_monte_carlo",
    "draft_order",
    "search_notes",
    "get_position",
}


class EchoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    n: int = Field(ge=1, le=5)


def _recording_registry() -> tuple[ToolRegistry, list[EchoArgs]]:
    seen: list[EchoArgs] = []

    def handler(a: EchoArgs) -> dict[str, int]:
        seen.append(a)
        return {"double": a.n * 2}

    return ToolRegistry([Tool("echo", "Echo n.", EchoArgs, handler)]), seen


def test_registry_holds_exactly_the_prd_tool_list() -> None:
    assert set(build_registry().names()) == PRD_TOOLS
    assert len(TOOL_NAMES) == len(PRD_TOOLS)


def test_every_tool_schema_is_valid_json_schema_for_an_object() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    for decl in build_registry().schemas():
        params = decl["parameters"]
        jsonschema.Draft202012Validator.check_schema(params)
        assert params["type"] == "object", decl["name"]
        assert decl["description"].strip(), decl["name"]


def test_schema_and_registry_agree_on_a_draft_order() -> None:
    jsonschema = pytest.importorskip("jsonschema")
    params = build_registry().get("draft_order").parameters()
    good: dict[str, Any] = {
        "side": "buy",
        "qty": 1,
        "limit_price": 20000.0,
        "stop_loss": 19990.0,
        "take_profit": 20020.0,
    }
    jsonschema.validate(good, params)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**good, "side": "long"}, params)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**good, "send_now": True}, params)


def test_valid_arguments_reach_the_handler_validated() -> None:
    reg, seen = _recording_registry()
    result = reg.call("echo", {"n": "3"})
    assert result.ok
    assert result.output == {"double": 6}
    assert seen == [EchoArgs(n=3)]


@pytest.mark.parametrize(
    "args",
    [{"n": 0}, {"n": "three"}, {}, {"n": 2, "extra": 1}],
    ids=["out_of_range", "wrong_type", "missing", "unknown_field"],
)
def test_invalid_arguments_fail_without_running_the_handler(args: dict[str, Any]) -> None:
    reg, seen = _recording_registry()
    result = reg.call("echo", args)
    assert not result.ok
    assert result.error_code == ErrorCode.E_TOOL_FAILED
    assert "invalid arguments" in (result.error or "")
    assert seen == []


def test_non_object_arguments_are_refused() -> None:
    reg, seen = _recording_registry()
    result = reg.call("echo", ["n", 1])  # type: ignore[arg-type]
    assert not result.ok
    assert seen == []


def test_unknown_tool_is_an_error_result_listing_the_real_tools() -> None:
    reg, _ = _recording_registry()
    result = reg.call("send_order", {})
    assert not result.ok
    assert "echo" in (result.error or "")


def test_handler_crash_becomes_an_error_result() -> None:
    def boom(_: EchoArgs) -> None:
        raise ZeroDivisionError("bad math")

    reg = ToolRegistry([Tool("boom", "Crash.", EchoArgs, boom)])
    result = reg.call("boom", {"n": 1})
    assert not result.ok
    assert "ZeroDivisionError" in (result.error or "")


def test_unwired_dependency_answers_unavailable() -> None:
    result = build_registry().call("get_position", {})
    assert not result.ok
    assert result.error_code == ErrorCode.E_TOOL_FAILED
    assert "unavailable" in (result.error or "")


def test_duplicate_tool_names_are_rejected() -> None:
    reg, _ = _recording_registry()
    with pytest.raises(ValueError, match="duplicate"):
        reg.register(Tool("echo", "Again.", EchoArgs, lambda a: a))
