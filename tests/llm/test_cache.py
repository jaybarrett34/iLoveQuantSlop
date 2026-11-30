"""ResponseCache and CachedProvider."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from llm_helpers import VALID_CALL, FakeRunner, envelope, ok_run

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import FakeProvider
from ilqs.llm.cache import OFFLINE_DETAIL, CachedProvider, ResponseCache, cache_key
from ilqs.llm.providers.claude_cli import ClaudeCLIProvider, RunnerTimeoutError

REQ = LLMRequest(system="s", prompt="call it", schema_name="MarketCall", temperature=0.2)


@pytest.fixture
def cache(tmp_path: Path) -> ResponseCache:
    return ResponseCache(tmp_path / "llm.sqlite")


def test_second_identical_request_is_served_from_cache(cache: ResponseCache) -> None:
    inner = FakeProvider()
    provider = CachedProvider(inner, cache)
    first, second = provider.complete(REQ), provider.complete(REQ)
    assert len(inner.calls) == 1
    assert (first.cached, second.cached) == (False, True)
    assert second.parsed == first.parsed


@pytest.mark.parametrize(
    "change",
    [{"system": "other"}, {"prompt": "other"}, {"schema_name": None}, {"temperature": 0.9}],
)
def test_key_changes_with_each_hashed_field(change: dict[str, object]) -> None:
    assert cache_key("p", "m", REQ) != cache_key("p", "m", REQ.model_copy(update=change))


def test_key_changes_with_provider_and_model() -> None:
    base = cache_key("claude", "sonnet", REQ)
    assert base != cache_key("gemini", "sonnet", REQ)
    assert base != cache_key("claude", "opus", REQ)


def test_log_tag_does_not_change_key() -> None:
    assert cache_key("p", "m", REQ) == cache_key("p", "m", REQ.model_copy(update={"tag": "x"}))


def test_transport_failures_are_not_cached(cache: ResponseCache) -> None:
    runner = FakeRunner(RunnerTimeoutError("slow"), ok_run(envelope(structured=VALID_CALL)))
    provider = CachedProvider(ClaudeCLIProvider("sonnet", runner=runner), cache)
    assert provider.complete(REQ).status is LLMStatus.TIMEOUT
    assert provider.complete(REQ).status is LLMStatus.OK
    assert len(runner.calls) == 2


def test_parse_errors_are_cached_as_model_output(cache: ResponseCache) -> None:
    inner = FakeProvider(scripted={"MarketCall": ["not json"]})
    provider = CachedProvider(inner, cache)
    provider.complete(REQ)
    again = provider.complete(REQ)
    assert again.status is LLMStatus.PARSE_ERROR
    assert again.cached
    assert len(inner.calls) == 1


def test_offline_miss_returns_error_without_calling_model(cache: ResponseCache) -> None:
    inner = FakeProvider()
    result = CachedProvider(inner, cache, offline=True).complete(REQ)
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert result.error_code == ErrorCode.E_PROVIDER_ERROR
    assert result.error_detail == OFFLINE_DETAIL
    assert inner.calls == []


def test_offline_hit_serves_recorded_answer(cache: ResponseCache) -> None:
    online = CachedProvider(FakeProvider(scripted={"MarketCall": [json.dumps(VALID_CALL)]}), cache)
    online.complete(REQ)
    offline_inner = FakeProvider()
    result = CachedProvider(offline_inner, cache, offline=True).complete(REQ)
    assert result.status is LLMStatus.OK
    assert result.parsed is not None
    assert result.parsed["direction"] == "down"
    assert offline_inner.calls == []


def test_cache_survives_reopening_the_file(tmp_path: Path) -> None:
    path = tmp_path / "llm.sqlite"
    first = ResponseCache(path)
    CachedProvider(FakeProvider(), first).complete(REQ)
    first.close()
    reopened = ResponseCache(path)
    assert len(reopened) == 1
    assert reopened.get(cache_key("fake", "fake-1", REQ)) is not None
