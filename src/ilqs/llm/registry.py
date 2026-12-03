"""Which models the app and experiments can use, by name.

Report:
    The model picker. Built-ins are ``claude`` (Claude Code CLI) and ``gemini``
    (Google API, shown only with a key). "Add model" registers any
    OpenAI-compatible server (for example Ollama) and saves it to
    ``cache/models.json``. Every provider handed out is wrapped in the response
    cache and a rate limiter, so callers get both for free.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.settings import Settings
from ilqs.llm.base import FakeProvider, LLMProvider
from ilqs.llm.cache import CachedProvider, ResponseCache
from ilqs.llm.providers.claude_cli import (
    NOT_FOUND,
    ClaudeBinary,
    ClaudeCLIProvider,
    MCPToolConfig,
    Runner,
    subprocess_runner,
)
from ilqs.llm.providers.gemini import GeminiProvider
from ilqs.llm.providers.openai_compat import OpenAICompatProvider
from ilqs.llm.ratelimit import RateLimitedProvider, TokenBucket

BUILTINS = ("claude", "gemini")
FAKE = "fake"
NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,47}$")


@dataclass(frozen=True)
class RateSpec:
    """Requests per second and burst for one provider's token bucket."""

    rate: float
    burst: float


#: Defaults until settings carry them (see docs/DECISIONS.md, "Requests from llm").
DEFAULT_RATES: dict[str, RateSpec] = {
    "claude": RateSpec(rate=0.5, burst=2),
    "gemini": RateSpec(rate=10 / 60, burst=1),  # free tier: about 10 requests per minute
}
CUSTOM_RATE = RateSpec(rate=2.0, burst=4)


@dataclass(frozen=True)
class CustomModel:
    """A user-added OpenAI-compatible model, as saved in ``models.json``."""

    name: str
    base_url: str
    model: str
    api_key_env: str | None = None
    json_mode: bool = True


class ProviderRegistry:
    """Looks up providers by name and remembers user-added models.

    Args:
        settings: Paths, model ids, keys and the offline switch.
        env: Environment to read ``ILQS_PROVIDER`` and custom API keys from.
            Defaults to ``os.environ``.
        claude_runner: Subprocess runner for the Claude CLI (tests inject a fake).
        mcp: MCP server config that gives Claude our tools.
        which: Executable lookup, for deciding whether ``claude`` is installed.
        claude_binary: How to find ``claude``; defaults to ``Settings.claude_bin``
            resolved with ``which`` and the usual install folders.
        sleep: Sleep used by the rate limiters.

    Report:
        ``ILQS_PROVIDER=fake`` switches every name to a deterministic fake model,
        which is how the app's end-to-end tests run without keys or network.
    """

    def __init__(
        self,
        settings: Settings,
        env: Mapping[str, str] | None = None,
        claude_runner: Runner = subprocess_runner,
        mcp: MCPToolConfig | None = None,
        which: Callable[[str], str | None] = shutil.which,
        sleep: Callable[[float], None] = time.sleep,
        claude_binary: ClaudeBinary | None = None,
    ) -> None:
        self.settings = settings
        self.env = os.environ if env is None else env
        self.claude_runner = claude_runner
        self.mcp = mcp
        self.which = which
        self.sleep = sleep
        self.claude_binary = claude_binary or ClaudeBinary(settings.claude_bin, which=which)
        self.path: Path = settings.cache_dir / "models.json"
        self._buckets: dict[str, TokenBucket] = {}
        self._cache: ResponseCache | None = None
        self._fake = FakeProvider()

    # ── modes and persistence ───────────────────────────────────────────────

    @property
    def fake_mode(self) -> bool:
        """True when ``ILQS_PROVIDER=fake``."""
        return self.env.get("ILQS_PROVIDER", "").lower() == FAKE

    def custom(self) -> dict[str, CustomModel]:
        """User-added models from ``models.json`` (empty if the file is missing)."""
        if not self.path.exists():
            return {}
        rows = json.loads(self.path.read_text()).get("models", [])
        return {r["name"]: CustomModel(**r) for r in rows}

    def _save(self, models: dict[str, CustomModel]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows = [asdict(m) for m in sorted(models.values(), key=lambda m: m.name)]
        self.path.write_text(json.dumps({"models": rows}, indent=2) + "\n")

    def add(
        self,
        name: str,
        base_url: str,
        model: str,
        api_key_env: str | None = None,
        json_mode: bool = True,
    ) -> CustomModel:
        """Register (or replace) an OpenAI-compatible model and persist it.

        Args:
            name: Registry name; lowercase letters, digits, ``_ . -``.
            base_url: Server root including ``/v1``.
            model: Model id on that server.
            api_key_env: Name of an environment variable holding the key, if any.
                The key itself is never written to disk.
            json_mode: Whether the server supports ``response_format``.

        Raises:
            IlqsError: ``E_CONFIG`` for a bad or reserved name or a non-HTTP URL.
        """
        if not NAME_PATTERN.match(name) or name in (*BUILTINS, FAKE):
            raise IlqsError(ErrorCode.E_CONFIG, f"invalid or reserved model name: {name!r}")
        if not base_url.startswith(("http://", "https://")) or not model:
            raise IlqsError(ErrorCode.E_CONFIG, "base_url must be http(s) and model non-empty")
        entry = CustomModel(name, base_url.rstrip("/"), model, api_key_env, json_mode)
        models = self.custom()
        models[name] = entry
        self._save(models)
        return entry

    def remove(self, name: str) -> bool:
        """Forget a user-added model. Returns False if it was not registered."""
        models = self.custom()
        if models.pop(name, None) is None:
            return False
        self._save(models)
        return True

    # ── listing ─────────────────────────────────────────────────────────────

    def list(self) -> list[dict[str, Any]]:
        """One dict per model for the UI picker.

        Keys: ``name``, ``kind`` (builtin, custom, fake), ``model``, ``available``,
        ``supports_temperature``, ``reason`` (why it is unavailable, or "").
        """
        rows: list[dict[str, Any]] = []
        if self.fake_mode:
            rows.append(_row(FAKE, "fake", self._fake.model, True, True, ""))
        claude_ok = self.fake_mode or self.claude_binary.find() is not None
        rows.append(
            _row(
                "claude",
                "builtin",
                self.settings.claude_model,
                claude_ok,
                False,
                "" if claude_ok else NOT_FOUND,
            )
        )
        gemini_ok, why = self._gemini_status()
        rows.append(_row("gemini", "builtin", self.settings.gemini_model, gemini_ok, True, why))
        for m in self.custom().values():
            rows.append(_row(m.name, "custom", m.model, True, True, ""))
        return rows

    def _gemini_status(self) -> tuple[bool, str]:
        if self.fake_mode:
            return True, ""
        if not self.settings.gemini_keys:
            return False, "GEMINI_API_KEYS not set"
        if not GeminiProvider.IMPLEMENTED:
            return True, "Gemini provider not implemented yet"
        return True, ""

    # ── lookup ──────────────────────────────────────────────────────────────

    def get(self, name: str | None = None, cached: bool = True) -> LLMProvider:
        """A ready-to-use provider for ``name`` (default: ``settings.default_model``).

        In fake mode every known name returns the shared ``FakeProvider``, unwrapped.
        Otherwise the provider is rate limited and, when ``cached``, wrapped in the
        response cache (offline mode follows ``settings.offline``).

        Raises:
            IlqsError: ``E_CONFIG`` for an unknown name.
        """
        key = name or self.settings.default_model
        known = {FAKE, *BUILTINS, *self.custom()}
        if key not in known or (key == FAKE and not self.fake_mode):
            raise IlqsError(ErrorCode.E_CONFIG, f"unknown model: {key!r}")
        if self.fake_mode:
            return self._fake
        provider: LLMProvider = RateLimitedProvider(self._build(key), self._bucket(key))
        if cached:
            provider = CachedProvider(provider, self.cache(), offline=self.settings.offline)
        return provider

    def cache(self) -> ResponseCache:
        """The shared response cache at ``cache_dir/llm.sqlite`` (opened on first use)."""
        if self._cache is None:
            self._cache = ResponseCache(self.settings.cache_dir / "llm.sqlite")
        return self._cache

    def _build(self, key: str) -> LLMProvider:
        if key == "claude":
            return ClaudeCLIProvider(
                self.settings.claude_model,
                binary=self.claude_binary,
                runner=self.claude_runner,
                mcp=self.mcp,
            )
        if key == "gemini":
            s = self.settings
            return GeminiProvider(
                s.gemini_model, keys=s.gemini_keys, cooldown_s=s.gemini_key_cooldown_s
            )
        m = self.custom()[key]
        api_key = self.env.get(m.api_key_env) if m.api_key_env else None
        return OpenAICompatProvider(
            m.model, m.base_url, name=m.name, api_key=api_key, json_mode=m.json_mode
        )

    def _bucket(self, key: str) -> TokenBucket:
        if key not in self._buckets:
            spec = DEFAULT_RATES.get(key, CUSTOM_RATE)
            self._buckets[key] = TokenBucket(spec.rate, spec.burst, sleep=self.sleep)
        return self._buckets[key]


def _row(
    name: str, kind: str, model: str, available: bool, temperature: bool, reason: str
) -> dict[str, Any]:
    return {
        "name": name,
        "kind": kind,
        "model": model,
        "available": available,
        "supports_temperature": temperature,
        "reason": reason,
    }
