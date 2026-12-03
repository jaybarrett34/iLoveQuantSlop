"""Gemini provider contract, with a recording fake client (no key, no network).

Run with ``ILQS_TEST_GEMINI=1`` (needs ``google-genai``). They check that the
request becomes the right SDK config, errors map to statuses, and a rate-limited
key hands over to the next one. The real-API run is ``test_provider_contract.py -k gemini``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import pytest
from llm_helpers import VALID_CALL

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus, MarketCall
from ilqs.llm.providers.gemini import GeminiProvider

MODEL = "gemini-3-flash-preview"
TOOL = {
    "name": "get_bars",
    "description": "Get bars.",
    "parameters": {
        "type": "object",
        "properties": {"start": {"type": "string"}},
        "required": ["start"],
    },
}

contract = pytest.mark.skipif(
    os.environ.get("ILQS_TEST_GEMINI") != "1", reason="set ILQS_TEST_GEMINI=1 to run"
)


# ── contract with a recording fake client (Camden's offline checks) ─────────


@dataclass
class FakeCall:
    name: str
    args: dict[str, Any]


@dataclass
class FakeUsage:
    prompt_token_count: int | None = 17
    candidates_token_count: int | None = 9


@dataclass
class FakeResponse:
    text: str | None = ""
    parsed: Any = None
    usage_metadata: Any = field(default_factory=FakeUsage)
    function_calls: list[FakeCall] | None = None


@dataclass
class FakeModelInfo:
    name: str
    supported_actions: list[str] | None


class FakeModels:
    """Stands in for ``client.models``: records each request, replays one reply."""

    def __init__(self, reply: FakeResponse | Exception, listing: list[FakeModelInfo]) -> None:
        self.reply = reply
        self.listing = listing
        self.requests: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> FakeResponse:
        self.requests.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def list(self) -> list[FakeModelInfo]:
        return self.listing


class FakeClient:
    def __init__(
        self, reply: FakeResponse | Exception, listing: list[FakeModelInfo] | None = None
    ) -> None:
        self.models = FakeModels(reply, listing or [])


def _provider(reply: FakeResponse | Exception, **kw: Any) -> tuple[GeminiProvider, FakeModels]:
    client = FakeClient(reply, **kw)
    return GeminiProvider(MODEL, client=client), client.models


def _config(models: FakeModels) -> Any:
    return models.requests[-1]["config"]


@contract
def test_gemini_schema_request_asks_for_json_with_a_schema() -> None:
    pytest.importorskip("google.genai")
    provider, models = _provider(FakeResponse(text='{"direction": "down"}'))
    provider.complete(LLMRequest(prompt="call it", schema_name="MarketCall"))
    config = _config(models)
    assert config.response_mime_type == "application/json"
    assert config.response_schema is not None or config.response_json_schema is not None
    assert models.requests[-1]["model"] == MODEL


@contract
def test_gemini_passes_temperature_and_system_through() -> None:
    pytest.importorskip("google.genai")
    provider, models = _provider(FakeResponse(text="ok"))
    provider.complete(LLMRequest(system="be terse", prompt="hi", temperature=0.7))
    config = _config(models)
    assert config.temperature == pytest.approx(0.7)
    assert "be terse" in str(config.system_instruction)


@contract
def test_gemini_maps_tools_to_declarations_and_returns_tool_calls() -> None:
    pytest.importorskip("google.genai")
    reply = FakeResponse(text="", function_calls=[FakeCall("get_bars", {"start": "2025-03-14"})])
    provider, models = _provider(reply)
    result = provider.complete(LLMRequest(prompt="show bars", tools=[TOOL]))
    config = _config(models)
    declared = [d.name for t in config.tools for d in (t.function_declarations or [])]
    assert declared == ["get_bars"]
    assert config.automatic_function_calling.disable is True
    assert result.tool_calls == [{"name": "get_bars", "arguments": {"start": "2025-03-14"}}]


@contract
def test_gemini_parsed_model_and_token_counts_reach_the_result() -> None:
    pytest.importorskip("google.genai")
    call = MarketCall.model_validate(VALID_CALL)
    provider, _ = _provider(FakeResponse(text=call.model_dump_json(), parsed=call))
    result = provider.complete(LLMRequest(prompt="call it", schema_name="MarketCall"))
    assert result.status is LLMStatus.OK
    assert MarketCall.model_validate(result.parsed) == call
    assert (result.tokens_in, result.tokens_out) == (17, 9)


@contract
def test_gemini_429_is_rate_limited() -> None:
    errors = pytest.importorskip("google.genai.errors")
    quota = errors.APIError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    provider, _ = _provider(quota)
    result = provider.complete(LLMRequest(prompt="hi"))
    assert result.status is LLMStatus.RATE_LIMITED
    assert result.error_code == ErrorCode.E_PROVIDER_RATE_LIMIT


@contract
def test_gemini_other_api_error_is_provider_error() -> None:
    errors = pytest.importorskip("google.genai.errors")
    bad = errors.APIError(400, {"error": {"message": "bad schema", "status": "INVALID_ARGUMENT"}})
    provider, _ = _provider(bad)
    result = provider.complete(LLMRequest(prompt="hi"))
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert result.error_code == ErrorCode.E_PROVIDER_ERROR


@contract
def test_gemini_list_models_keeps_text_models_without_prefix() -> None:
    pytest.importorskip("google.genai")
    listing = [
        FakeModelInfo("models/gemini-3-flash-preview", ["generateContent", "countTokens"]),
        FakeModelInfo("models/text-embedding-004", ["embedContent"]),
        FakeModelInfo("models/gemini-2.5-pro", ["generateContent"]),
        FakeModelInfo("models/legacy", None),
    ]
    provider, _ = _provider(FakeResponse(), listing=listing)
    assert provider.list_models() == ["gemini-2.5-pro", "gemini-3-flash-preview"]


@contract
def test_gemini_rotates_to_the_next_key_after_a_429() -> None:
    errors = pytest.importorskip("google.genai.errors")
    quota = errors.APIError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    provider = GeminiProvider(MODEL, keys=["key-a", "key-b"])
    ok = FakeClient(FakeResponse(text="ok"))
    provider._clients = {"key-a": FakeClient(quota), "key-b": ok}
    results = [provider.complete(LLMRequest(prompt="hi")) for _ in range(2)]
    assert [r.status for r in results] == [LLMStatus.OK, LLMStatus.OK]
    assert len(ok.models.requests) == 2  # key-a is cooling down, so both land on key-b


@contract
def test_gemini_all_keys_rate_limited_is_rate_limited() -> None:
    errors = pytest.importorskip("google.genai.errors")
    quota = errors.APIError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    provider = GeminiProvider(MODEL, keys=["key-a", "key-b"])
    provider._clients = {"key-a": FakeClient(quota), "key-b": FakeClient(quota)}
    result = provider.complete(LLMRequest(prompt="hi"))
    assert result.status is LLMStatus.RATE_LIMITED
    assert result.error_code == ErrorCode.E_PROVIDER_RATE_LIMIT
