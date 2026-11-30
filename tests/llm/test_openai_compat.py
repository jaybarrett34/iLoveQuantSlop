"""OpenAICompatProvider over a fake httpx transport."""

from __future__ import annotations

import json

import httpx
from llm_helpers import FakeTransport, chat_response

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.providers.openai_compat import OpenAICompatProvider

BASE = "http://localhost:11434/v1"


def _provider(response: httpx.Response, **kw: object) -> tuple[OpenAICompatProvider, FakeTransport]:
    transport = FakeTransport(lambda r: response)
    return OpenAICompatProvider("llama3.1", BASE, transport=transport, **kw), transport  # type: ignore[arg-type]


def _ok(content: str = "{}", **extra: object) -> httpx.Response:
    return httpx.Response(200, json=chat_response(content, **extra))


def test_posts_system_then_user_to_chat_completions() -> None:
    provider, transport = _provider(_ok())
    provider.complete(LLMRequest(system="sys", prompt="usr"))
    req = transport.requests[0]
    assert req.url == httpx.URL(f"{BASE}/chat/completions")
    assert transport.last_json()["messages"] == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "usr"},
    ]


def test_schema_requests_use_json_mode_when_enabled() -> None:
    provider, transport = _provider(_ok())
    provider.complete(LLMRequest(prompt="p", schema_name="MarketCall"))
    assert transport.last_json()["response_format"] == {"type": "json_object"}


def test_json_mode_can_be_turned_off_for_servers_that_reject_it() -> None:
    provider, transport = _provider(_ok(), json_mode=False)
    provider.complete(LLMRequest(prompt="p", schema_name="MarketCall"))
    assert "response_format" not in transport.last_json()


def test_temperature_sent_only_when_set() -> None:
    provider, transport = _provider(_ok())
    provider.complete(LLMRequest(prompt="p"))
    assert "temperature" not in transport.last_json()
    provider.complete(LLMRequest(prompt="p", temperature=0.7))
    assert transport.last_json()["temperature"] == 0.7


def test_tools_sent_as_function_tools_and_calls_parsed() -> None:
    tool = {"name": "get_bars", "description": "d", "parameters": {"type": "object"}}
    call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "get_bars", "arguments": json.dumps({"minutes": 30})},
    }
    provider, transport = _provider(_ok("", tool_calls=[call]))
    result = provider.complete(LLMRequest(prompt="p", tools=[tool]))
    assert transport.last_json()["tools"] == [{"type": "function", "function": tool}]
    assert result.tool_calls == [{"id": "c1", "name": "get_bars", "arguments": {"minutes": 30}}]


def test_usage_maps_to_token_counts() -> None:
    provider, _ = _provider(_ok("hi"))
    result = provider.complete(LLMRequest(prompt="p"))
    assert (result.tokens_in, result.tokens_out) == (21, 8)


def test_bearer_token_sent_when_api_key_given() -> None:
    provider, transport = _provider(_ok(), api_key="sk-test")
    provider.complete(LLMRequest(prompt="p"))
    assert transport.requests[0].headers["authorization"] == "Bearer sk-test"


def test_http_429_is_rate_limited() -> None:
    provider, _ = _provider(httpx.Response(429, text="slow down"))
    result = provider.complete(LLMRequest(prompt="p"))
    assert result.status is LLMStatus.RATE_LIMITED
    assert result.error_code == ErrorCode.E_PROVIDER_RATE_LIMIT


def test_http_500_is_provider_error_with_status_in_detail() -> None:
    provider, _ = _provider(httpx.Response(500, text="boom"))
    result = provider.complete(LLMRequest(prompt="p"))
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert result.error_detail is not None
    assert "HTTP 500" in result.error_detail


def test_read_timeout_is_timeout() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("read timed out", request=request)

    provider = OpenAICompatProvider("m", BASE, transport=FakeTransport(slow))
    result = provider.complete(LLMRequest(prompt="p"))
    assert result.status is LLMStatus.TIMEOUT
    assert result.error_code == ErrorCode.E_PROVIDER_TIMEOUT


def test_response_without_choices_is_provider_error() -> None:
    provider, _ = _provider(httpx.Response(200, json={"error": "model not loaded"}))
    assert provider.complete(LLMRequest(prompt="p")).status is LLMStatus.PROVIDER_ERROR


def test_list_models_returns_sorted_ids() -> None:
    body = {"data": [{"id": "qwen2.5"}, {"id": "llama3.1"}]}
    provider, transport = _provider(httpx.Response(200, json=body))
    assert provider.list_models() == ["llama3.1", "qwen2.5"]
    assert transport.requests[0].url == httpx.URL(f"{BASE}/models")
