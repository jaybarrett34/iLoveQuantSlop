"""Gemini through Google's ``google-genai`` SDK. Implemented by Camden.

Camden, start here. Everything you need is in this docstring and in the
``TODO(camden)`` comments below. You only edit this one file (plus one line in
``docs/DECISIONS.md`` at the end).

What this file is for
    The app and the experiments talk to every AI model through one request
    shape (``LLMRequest``) and one answer shape (``LLMResult``), both defined in
    ``src/ilqs/core/models.py``. Claude already works (see
    ``providers/claude_cli.py``), and so does any local model through
    ``providers/openai_compat.py``, which is a good example to copy from. Your
    job is to make Gemini speak the same shapes, so the same experiment can run
    on both model families and be compared. You do not touch prompts,
    statistics, caching, rate limiting or the app.

What the base class already does for you
    ``LLMProvider.complete`` (in ``src/ilqs/llm/base.py``) calls your ``_call``,
    times it, validates the JSON against our Pydantic schema, and turns any
    ``ProviderFailure`` you raise into a result row with a status and an error
    code. So ``_call`` only translates: our request in, Gemini's answer out.
    Never let any other exception escape ``_call``.

What you implement (four things)
    1. ``__init__``: build a ``genai.Client`` from the API key, or keep the
       client passed in (the tests pass a fake one). No network calls here.
    2. ``_call``:
       a. Structured output. When ``req.schema_name`` is set (for example
          "MarketCall"), ask for JSON with ``response_mime_type =
          "application/json"`` and ``response_schema`` set to the Pydantic class
          from ``schema_for(req.schema_name)``. If Gemini rejects that schema,
          pass the plain dict from ``json_schema(req.schema_name)`` as
          ``response_json_schema`` instead.
       b. Temperature. Gemini accepts it (Claude does not), so pass
          ``req.temperature`` through. None means "use Gemini's default".
          This is why the temperature sweep experiment runs on Gemini only.
       c. Tool (function) calling. ``req.tools`` is a list of dicts with
          ``name``, ``description`` and ``parameters`` (a JSON schema). Turn
          each into a ``types.FunctionDeclaration`` and turn automatic function
          calling off: our own code runs the tools. Return the calls Gemini
          asked for in ``meta["tool_calls"]`` as ``{"name": str, "arguments":
          dict}``.
       d. Errors. HTTP 429 (quota or rate limit) must raise
          ``ProviderFailure(LLMStatus.RATE_LIMITED, ErrorCode.E_PROVIDER_RATE_LIMIT,
          ...)``. Timeouts raise TIMEOUT with ``E_PROVIDER_TIMEOUT``. Every other
          SDK or network error raises PROVIDER_ERROR with ``E_PROVIDER_ERROR``.
    3. ``list_models``: the model names your key can use for text generation,
       sorted, without the ``models/`` prefix.
    4. Set ``IMPLEMENTED = True`` on the class when all of the above works.

How the app treats Gemini while you work
    ``ProviderRegistry`` (``src/ilqs/llm/registry.py``) lists Gemini as
    unavailable, with the reason "GEMINI_API_KEY not set", until
    ``GEMINI_API_KEY`` is present in the environment or in ``.env``. With a key
    but ``IMPLEMENTED = False`` it shows Gemini with the reason "Gemini provider
    not implemented yet", and every call comes back as a PROVIDER_ERROR row
    instead of crashing. So nothing you do here can break the rest of the app.
    Get a free key at https://aistudio.google.com/apikey and put it in ``.env``
    as ``GEMINI_API_KEY=...``. Never commit ``.env`` and never hard-code the key.

Docs to read (about 10 minutes)
    - Quickstart: https://ai.google.dev/gemini-api/docs/quickstart?lang=python
    - Structured output: https://ai.google.dev/gemini-api/docs/structured-output
    - Function calling: https://ai.google.dev/gemini-api/docs/function-calling
    - SDK reference: https://googleapis.github.io/python-genai/

How to check your work
    Install the SDK once::

        uv sync --extra gemini --extra dev

    Offline checks with a fake client (no key, no network, run these first)::

        ILQS_TEST_GEMINI=1 uv run pytest tests/llm/test_gemini.py -q

    The full provider contract against the real API (uses a little free quota)::

        ILQS_TEST_GEMINI=1 GEMINI_API_KEY=your-key uv run pytest tests/llm -k gemini -q

    Lint and types, which must also be clean::

        uv run ruff check src/ilqs/llm && uv run ruff format --check src/ilqs/llm
        uv run mypy

    Without ``ILQS_TEST_GEMINI=1`` the Gemini tests are skipped, so the rest of
    the team is never blocked by this file. You are done when all of the above
    is green and ``uv run ilqs eval run configs/pilot.yaml --provider gemini``
    writes a run folder under ``artifacts/``.

Last step: record the model
    Use ``list_models()`` to confirm the id in ``Settings.gemini_model``
    (``src/ilqs/core/settings.py``, default ``gemini-3-flash-preview``) exists
    for your key. Then add one dated line to ``docs/DECISIONS.md`` with the
    exact model id and its knowledge cutoff as Google documents it (with the
    link). The contamination test uses that cutoff date.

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

NOT_IMPLEMENTED = "not implemented: see docstring"
#: Per-request timeout. The SDK takes milliseconds.
TIMEOUT_MS = 120_000
#: Preview models such as ``gemini-3-flash-preview`` are served on v1beta only;
#: google-genai 3.x defaults to v1, which answers 404 for them.
API_VERSION = "v1beta"

T = TypeVar("T")


def _not_implemented() -> ProviderFailure:
    return ProviderFailure(LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, NOT_IMPLEMENTED)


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

    def __init__(self, model: str, api_key: str | None = None, client: Any = None) -> None:
        super().__init__(model)
        self.api_key = api_key
        if client is None and api_key:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(api_version=API_VERSION, timeout=TIMEOUT_MS),
            )
        self.client = client

    def _require_client(self) -> Any:
        if self.client is None:
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, "GEMINI_API_KEY not set"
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
        client = self._require_client()
        config = self.config(req, plain_schema)
        return _guarded(
            lambda: client.models.generate_content(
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
        client = self._require_client()
        listing = _guarded(lambda: list(client.models.list()))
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
