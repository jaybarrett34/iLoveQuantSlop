"""ProviderRegistry: listing, persistence of added models, fake mode and wrapping."""

from __future__ import annotations

import json

import pytest
from llm_helpers import VALID_CALL, FakeRunner, envelope, ok_run

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.core.settings import Settings
from ilqs.llm.cache import OFFLINE_DETAIL
from ilqs.llm.providers.claude_cli import ClaudeBinary
from ilqs.llm.providers.openai_compat import OpenAICompatProvider
from ilqs.llm.registry import ProviderRegistry

REQ = LLMRequest(prompt="call it", schema_name="MarketCall")


def _registry(
    settings: Settings,
    env: dict[str, str] | None = None,
    runner: FakeRunner | None = None,
    claude_installed: bool = True,
) -> ProviderRegistry:
    return ProviderRegistry(
        settings,
        env=env or {},
        claude_runner=runner or FakeRunner(),
        which=lambda _: "/usr/bin/claude" if claude_installed else None,
        sleep=lambda _: None,
        claude_binary=ClaudeBinary(
            settings.claude_bin,
            which=lambda _: "/usr/bin/claude" if claude_installed else None,
            home=settings.cache_dir / "no-home",
            system_dirs=(),
        ),
    )


def _by_name(reg: ProviderRegistry) -> dict[str, dict[str, object]]:
    return {row["name"]: row for row in reg.list()}


def test_gemini_hidden_without_key(settings: Settings) -> None:
    gemini = _by_name(_registry(settings.model_copy(update={"gemini_api_key": None})))["gemini"]
    assert gemini["available"] is False
    assert gemini["reason"] == "GEMINI_API_KEYS not set"


def test_gemini_available_with_key(settings: Settings) -> None:
    rows = _by_name(_registry(settings.model_copy(update={"gemini_api_key": "k"})))
    assert rows["gemini"]["available"] is True


def test_claude_unavailable_when_cli_missing(settings: Settings) -> None:
    claude = _by_name(_registry(settings, claude_installed=False))["claude"]
    assert claude["available"] is False
    assert "ILQS_CLAUDE_BIN" in str(claude["reason"])
    assert claude["supports_temperature"] is False


def test_added_model_persists_to_models_json(settings: Settings) -> None:
    _registry(settings).add("ollama-llama", "http://localhost:11434/v1/", "llama3.1")
    saved = json.loads((settings.cache_dir / "models.json").read_text())
    assert saved["models"][0]["base_url"] == "http://localhost:11434/v1"
    fresh = _registry(settings)
    assert _by_name(fresh)["ollama-llama"]["kind"] == "custom"
    assert isinstance(fresh.get("ollama-llama", cached=False).inner, OpenAICompatProvider)  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("name", "url"),
    [
        ("claude", "http://x/v1"),
        ("Bad Name", "http://x/v1"),
        ("ok", "ftp://x"),
        ("fake", "http://x"),
    ],
)
def test_add_rejects_reserved_or_invalid_entries(settings: Settings, name: str, url: str) -> None:
    with pytest.raises(IlqsError) as info:
        _registry(settings).add(name, url, "m")
    assert info.value.code is ErrorCode.E_CONFIG


def test_remove_forgets_added_model(settings: Settings) -> None:
    reg = _registry(settings)
    reg.add("local", "http://localhost:8000/v1", "m")
    assert reg.remove("local") is True
    assert "local" not in _by_name(_registry(settings))
    assert reg.remove("local") is False


def test_unknown_name_is_config_error(settings: Settings) -> None:
    with pytest.raises(IlqsError) as info:
        _registry(settings).get("gpt-17")
    assert info.value.code is ErrorCode.E_CONFIG


def test_fake_name_only_exists_in_fake_mode(settings: Settings) -> None:
    with pytest.raises(IlqsError):
        _registry(settings).get("fake")


def test_fake_mode_lists_fake_first_and_routes_every_name_to_it(settings: Settings) -> None:
    runner = FakeRunner()
    reg = _registry(settings, env={"ILQS_PROVIDER": "fake"}, runner=runner)
    assert reg.list()[0]["name"] == "fake"
    result = reg.get("claude").complete(REQ)
    assert result.provider == "fake"
    assert result.status is LLMStatus.OK
    assert runner.calls == []


def test_default_name_comes_from_settings(settings: Settings) -> None:
    runner = FakeRunner(ok_run(envelope(structured=VALID_CALL)))
    reg = _registry(settings.model_copy(update={"default_model": "claude"}), runner=runner)
    assert reg.get().complete(REQ).provider == "claude"


def test_registry_providers_are_cached_on_disk(settings: Settings) -> None:
    runner = FakeRunner(ok_run(envelope(structured=VALID_CALL)))
    reg = _registry(settings, runner=runner)
    provider = reg.get("claude")
    first, second = provider.complete(REQ), provider.complete(REQ)
    assert len(runner.calls) == 1
    assert second.cached
    assert not first.cached
    assert (settings.cache_dir / "llm.sqlite").exists()


def test_offline_setting_serves_cache_only(settings: Settings) -> None:
    runner = FakeRunner()
    reg = _registry(settings.model_copy(update={"offline": True}), runner=runner)
    result = reg.get("claude").complete(REQ)
    assert result.error_detail == OFFLINE_DETAIL
    assert runner.calls == []


def test_custom_model_reads_api_key_from_named_env_var(settings: Settings) -> None:
    reg = _registry(settings, env={"MY_KEY": "sk-local"})
    reg.add("vllm", "http://localhost:8000/v1", "qwen", api_key_env="MY_KEY")
    provider = reg.get("vllm", cached=False).inner  # type: ignore[attr-defined]
    assert isinstance(provider, OpenAICompatProvider)
    assert provider._client.headers["authorization"] == "Bearer sk-local"
    assert "sk-local" not in (settings.cache_dir / "models.json").read_text()
