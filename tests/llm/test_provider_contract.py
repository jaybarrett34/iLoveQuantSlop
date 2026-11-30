"""One contract, every provider.

Each provider is built three ways by a ``Harness``: answering with a valid
MarketCall, answering with text that is not JSON, and failing in transport.
Fake-backed builds need no keys or network. The real Gemini build runs only
with ``ILQS_TEST_GEMINI=1`` and ``GEMINI_API_KEY`` set (Camden's check).
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from llm_helpers import VALID_CALL, FakeRunner, FakeTransport, chat_response, envelope, ok_run

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus, MarketCall
from ilqs.llm.base import FakeProvider, LLMProvider
from ilqs.llm.providers.claude_cli import ClaudeCLIProvider, RunnerTimeoutError
from ilqs.llm.providers.gemini import GeminiProvider
from ilqs.llm.providers.openai_compat import OpenAICompatProvider

NOT_JSON = "I think it goes up, probably."
REQUEST = LLMRequest(
    system="Answer with JSON only.",
    prompt=(
        "Return a MarketCall JSON object for MNQ: direction down, confidence 0.62, "
        "horizon_minutes 15, a one-sentence rationale, key_levels [20010.25]."
    ),
    schema_name="MarketCall",
)


@dataclass
class Harness:
    """Builds one provider in each of the three states the contract checks."""

    ok: Callable[[], LLMProvider]
    not_json: Callable[[], LLMProvider]
    broken: Callable[[], LLMProvider] | None
    scripted: bool  # True when ``ok`` replays VALID_CALL exactly


# ── per-provider builders ───────────────────────────────────────────────────


def _claude() -> Harness:
    def build(*outputs: Any) -> ClaudeCLIProvider:
        return ClaudeCLIProvider("sonnet", runner=FakeRunner(*outputs))

    return Harness(
        ok=lambda: build(ok_run(envelope(structured=VALID_CALL, result=json.dumps(VALID_CALL)))),
        not_json=lambda: build(ok_run(envelope(result=NOT_JSON))),
        broken=lambda: build(RunnerTimeoutError("timed out after 180 s")),
        scripted=True,
    )


def _openai_compat() -> Harness:
    def build(handler: Callable[[httpx.Request], httpx.Response]) -> OpenAICompatProvider:
        return OpenAICompatProvider(
            "llama3.1", "http://localhost:11434/v1", transport=FakeTransport(handler)
        )

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    return Harness(
        ok=lambda: build(lambda r: httpx.Response(200, json=chat_response(json.dumps(VALID_CALL)))),
        not_json=lambda: build(lambda r: httpx.Response(200, json=chat_response(NOT_JSON))),
        broken=lambda: build(refuse),
        scripted=True,
    )


def _fake() -> Harness:
    return Harness(
        ok=lambda: FakeProvider(scripted={"MarketCall": [json.dumps(VALID_CALL)]}),
        not_json=lambda: FakeProvider(scripted={"MarketCall": [NOT_JSON]}),
        broken=None,  # FakeProvider has no transport to break
        scripted=True,
    )


class _StubModels:
    """Minimal ``client.models`` for the Gemini failure cases."""

    def __init__(self, reply: Callable[[], Any]) -> None:
        self.reply = reply

    def generate_content(self, **_: Any) -> Any:
        return self.reply()


class _StubClient:
    def __init__(self, reply: Callable[[], Any]) -> None:
        self.models = _StubModels(reply)


@dataclass
class _StubResponse:
    text: str
    parsed: Any = None
    usage_metadata: Any = None
    function_calls: Any = None


def _gemini() -> Harness:
    if os.environ.get("ILQS_TEST_GEMINI") != "1" or not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("real Gemini runs only with ILQS_TEST_GEMINI=1 and GEMINI_API_KEY")
    errors = pytest.importorskip("google.genai.errors")
    model = os.environ.get("ILQS_GEMINI_MODEL", "gemini-3-flash-preview")

    def unavailable() -> Any:
        raise errors.APIError(503, {"error": {"message": "unavailable", "status": "UNAVAILABLE"}})

    return Harness(
        ok=lambda: GeminiProvider(model, api_key=os.environ["GEMINI_API_KEY"]),
        not_json=lambda: GeminiProvider(model, client=_StubClient(lambda: _StubResponse(NOT_JSON))),
        broken=lambda: GeminiProvider(model, client=_StubClient(unavailable)),
        scripted=False,
    )


BUILDERS: dict[str, Callable[[], Harness]] = {
    "claude": _claude,
    "openai_compat": _openai_compat,
    "fake": _fake,
    "gemini": _gemini,
}


@pytest.fixture(
    params=[
        "claude",
        "openai_compat",
        "fake",
        pytest.param("gemini", marks=pytest.mark.network),
    ]
)
def harness(request: pytest.FixtureRequest) -> Harness:
    return BUILDERS[request.param]()


# ── the contract ────────────────────────────────────────────────────────────


class TestProviderContract:
    def test_valid_json_is_ok_and_parsed_as_market_call(self, harness: Harness) -> None:
        result = harness.ok().complete(REQUEST)
        assert result.status is LLMStatus.OK, result.error_detail
        assert result.error_code is None
        call = MarketCall.model_validate(result.parsed)
        if harness.scripted:
            assert call == MarketCall.model_validate(VALID_CALL)

    def test_non_json_reply_is_parse_error_not_exception(self, harness: Harness) -> None:
        result = harness.not_json().complete(REQUEST)
        assert result.status is LLMStatus.PARSE_ERROR
        assert result.error_code == ErrorCode.E_PARSE_SCHEMA
        assert result.parsed is None
        assert result.text == NOT_JSON

    def test_transport_error_is_non_ok_with_error_code(self, harness: Harness) -> None:
        if harness.broken is None:
            pytest.skip("provider has no transport layer")
        result = harness.broken().complete(REQUEST)
        assert result.status is not LLMStatus.OK
        assert result.error_code in {
            ErrorCode.E_PROVIDER_ERROR,
            ErrorCode.E_PROVIDER_TIMEOUT,
            ErrorCode.E_PROVIDER_RATE_LIMIT,
        }
        assert result.error_detail

    def test_latency_is_recorded_on_success_and_failure(self, harness: Harness) -> None:
        results = [harness.ok().complete(REQUEST), harness.not_json().complete(REQUEST)]
        if harness.broken is not None:
            results.append(harness.broken().complete(REQUEST))
        assert all(r.latency_ms > 0 for r in results)
