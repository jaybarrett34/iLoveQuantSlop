"""Gemini through Google's ``google-genai`` SDK (written by Camden).

Translates our ``LLMRequest`` into one ``generate_content`` call and the answer
back into ``(text, meta)``; ``LLMProvider.complete`` does the timing, schema
validation and error rows.

- Structured output: ``response_schema`` from the Pydantic class, retried once
  with the plain JSON schema when Gemini answers HTTP 400.
- Temperature passes through (Claude ignores it), so temperature sweeps run here.
- Tools: function declarations with automatic calling off; our code runs them
  and the calls come back in ``meta["tool_calls"]``.
- Errors: 429 is RATE_LIMITED, timeouts TIMEOUT, anything else PROVIDER_ERROR.
- Keys: rotates over ``GEMINI_API_KEYS`` (the same pool voice uses). A key that
  answers 429 cools down and one that answers 401/403 is dropped, then the next
  key is tried. A client passed in (tests) is used as is, without rotation.
- Preview models live on ``v1beta``; the SDK defaults to ``v1``.

Checks: ``ILQS_TEST_GEMINI=1 uv run pytest tests/llm -k gemini`` (add
``GEMINI_API_KEY`` for the real API).

Report:
    The Gemini half of the model comparison. Gemini accepts a temperature, so
    the temperature sweep runs here. It also has a different training cutoff
    from Claude, which the contamination test relies on.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import LLMProvider, ProviderFailure, json_schema, schema_for
from ilqs.llm.keypool import KeyPool, NoHealthyKeyError

#: Per-request timeout. The SDK takes milliseconds.
TIMEOUT_MS = 120_000
#: Preview models such as ``gemini-3-flash-preview`` are served on v1beta only;
#: google-genai 3.x defaults to v1, which answers 404 for them.
API_VERSION = "v1beta"

T = TypeVar("T")


class _KeyRejectedError(Exception):
    """A per-key failure the pool should rotate past (carries the HTTP status)."""

    def __init__(self, status_code: int, failure: ProviderFailure) -> None:
        super().__init__(str(failure))
        self.status_code = status_code
        self.failure = failure


def _rotatable(f: ProviderFailure) -> int | None:
    """429, 401 or 403 from a ``ProviderFailure``; None for anything else."""
    if f.status == LLMStatus.RATE_LIMITED:
        return 429
    for code in (401, 403):
        if f.detail.startswith(f"HTTP {code}"):
            return code
    return None


def _guarded(fn: Callable[[], T]) -> T:
    """Run one SDK call and turn every failure into a ``ProviderFailure``.

    429 is RATE_LIMITED, timeouts are TIMEOUT, every other SDK, network or
    unexpected error is PROVIDER_ERROR. Nothing else escapes.
    """
    from google.genai import errors

    try:
        return fn()
    except errors.APIError as e:
        if e.code == 429:
            raise ProviderFailure(
                LLMStatus.RATE_LIMITED, ErrorCode.E_PROVIDER_RATE_LIMIT, str(e)
            ) from e
        raise ProviderFailure(
            LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, f"HTTP {e.code}: {e}"
        ) from e
    except httpx.TimeoutException as e:
        raise ProviderFailure(LLMStatus.TIMEOUT, ErrorCode.E_PROVIDER_TIMEOUT, str(e)) from e
    except TimeoutError as e:
        raise ProviderFailure(LLMStatus.TIMEOUT, ErrorCode.E_PROVIDER_TIMEOUT, str(e)) from e
    except ProviderFailure:
        raise
    except Exception as e:  # SDK or transport errors must come back as data, never a crash.
        raise ProviderFailure(
            LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, f"{type(e).__name__}: {e}"
        ) from e


class GeminiProvider(LLMProvider):
    """``LLMProvider`` for Google Gemini.

    Args:
        model: Gemini model id, e.g. ``gemini-3-flash-preview`` (from settings).
        api_key: The key from ``GEMINI_API_KEY``. Never hard-code it.
        client: An already-built ``genai.Client``. Tests pass a fake here. When
            None, ``__init__`` builds a real one from ``api_key``.

    Report:
        Uses Gemini's native JSON mode (``response_schema``) so answers come back
        already shaped like our MarketCall, and native function calling for tools.
        If Gemini rejects a Pydantic schema, the request is retried once with the
        plain JSON schema (``response_json_schema``) before it counts as a failure.
    """

    name = "gemini"
    supports_temperature = True
    supports_tools = True
    #: Flip to True when ``_call`` and ``list_models`` work. The registry and tests read it.
    IMPLEMENTED = True

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        client: Any = None,
        keys: list[str] | None = None,
        cooldown_s: float = 60.0,
    ) -> None:
        super().__init__(model)
        pool_keys = list(dict.fromkeys([*(keys or []), *([api_key] if api_key else [])]))
        self.api_key = pool_keys[0] if pool_keys else None
        self.pool = KeyPool(pool_keys, cooldown_s) if client is None else None
        self._clients: dict[str, Any] = {}
        if client is None and self.api_key:
            client = self._client_for(self.api_key)
        self.client = client

    def _client_for(self, key: str) -> Any:
        """One SDK client per key, built on first use (no network)."""
        if key not in self._clients:
            from google import genai
            from google.genai import types

            self._clients[key] = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(api_version=API_VERSION, timeout=TIMEOUT_MS),
            )
        return self._clients[key]

    def _rotate(self, call: Callable[[Any], T]) -> T:
        """Run ``call(client)`` on the next usable key; 429/401/403 move to the next key."""
        if self.pool is None or len(self.pool) <= 1:
            client = self._require_client()
            return _guarded(lambda: call(client))

        def attempt(key: str) -> T:
            client = self._client_for(key)
            try:
                return _guarded(lambda: call(client))
            except ProviderFailure as f:
                code = _rotatable(f)
                if code is None:
                    raise
                raise _KeyRejectedError(code, f) from f

        try:
            return self.pool.call(attempt)
        except NoHealthyKeyError as e:
            raise ProviderFailure(
                LLMStatus.RATE_LIMITED, ErrorCode.E_PROVIDER_RATE_LIMIT, str(e)
            ) from e

    def _require_client(self) -> Any:
        if self.client is None:
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, "GEMINI_API_KEYS not set"
            )
        return self.client

    def config(self, req: LLMRequest, plain_schema: bool = False) -> Any:
        """The ``GenerateContentConfig`` for one request (no network).

        Args:
            req: The request to translate.
            plain_schema: Send the JSON schema dict instead of the Pydantic class.
        """
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=req.system or None,
            temperature=req.temperature,
            max_output_tokens=req.max_tokens,
        )
        if req.schema_name:
            config.response_mime_type = "application/json"
            if plain_schema:
                config.response_json_schema = json_schema(req.schema_name)
            else:
                config.response_schema = schema_for(req.schema_name)
        if req.tools:
            config.tools = [
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=t["name"],
                            description=t.get("description", ""),
                            parameters_json_schema=t.get("parameters") or {},
                        )
                        for t in req.tools
                    ]
                )
            ]
            config.automatic_function_calling = types.AutomaticFunctionCallingConfig(disable=True)
        return config

    def _generate(self, req: LLMRequest, plain_schema: bool) -> Any:
        config = self.config(req, plain_schema)
        return self._rotate(
            lambda c: c.models.generate_content(
                model=self.model, contents=req.prompt, config=config
            )
        )

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        """Send one request to Gemini and return ``(text, meta)``.

        Args:
            req: ``system`` is the instructions, ``prompt`` the question,
                ``schema_name`` names the answer shape, ``temperature`` may be
                None, ``max_tokens`` caps the answer, ``tools`` lists tool
                schemas as ``{"name", "description", "parameters"}`` dicts.

        Returns:
            ``(text, meta)``. ``text`` is ``response.text`` (or "" if None).
            ``meta`` holds ``tokens_in``, ``tokens_out``, ``tool_calls`` (a list
            of ``{"name": str, "arguments": dict}``) and, when the SDK parsed
            the JSON for you, ``parsed`` (a plain dict).

        Raises:
            ProviderFailure: For every Gemini or network error, never anything
                else. 429 is RATE_LIMITED, timeouts are TIMEOUT.
        """
        try:
            resp = self._generate(req, plain_schema=False)
        except ProviderFailure as e:
            # A 400 on a schema request usually means Gemini rejected the Pydantic
            # schema; the plain JSON schema path accepts more of JSON Schema.
            if not (req.schema_name and e.detail.startswith("HTTP 400")):
                raise
            resp = self._generate(req, plain_schema=True)
        return _guarded(lambda: _unpack(resp))

    def list_models(self) -> list[str]:
        """Names of the Gemini models this key can call to generate text.

        Returns:
            Sorted names without the ``models/`` prefix.

        Raises:
            ProviderFailure: On any SDK or network error (same mapping as ``_call``).
        """
        listing = self._rotate(lambda c: list(c.models.list()))
        return sorted(
            str(m.name).removeprefix("models/")
            for m in listing
            if "generateContent" in (m.supported_actions or [])
        )


def _unpack(resp: Any) -> tuple[str, dict[str, Any]]:
    """Pull text, token counts, tool calls and the parsed object out of a response."""
    usage = getattr(resp, "usage_metadata", None)
    tool_calls = [
        {"name": c.name, "arguments": dict(c.args or {})}
        for c in (getattr(resp, "function_calls", None) or [])
    ]
    meta: dict[str, Any] = {
        "tokens_in": int(getattr(usage, "prompt_token_count", 0) or 0),
        "tokens_out": int(getattr(usage, "candidates_token_count", 0) or 0),
        "tool_calls": tool_calls,
    }
    parsed = getattr(resp, "parsed", None)
    if isinstance(parsed, BaseModel):
        meta["parsed"] = parsed.model_dump(mode="json")
    elif isinstance(parsed, dict):
        meta["parsed"] = parsed
    return str(getattr(resp, "text", None) or ""), meta
