"""Any server that speaks the OpenAI ``/v1/chat/completions`` API (Ollama, vLLM, LM Studio).

Report:
    The "Add model" path: lets the same experiment run on a local open model
    by giving a base URL and model name, with no code changes.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import LLMProvider, ProviderFailure


class OpenAICompatProvider(LLMProvider):
    """``LLMProvider`` over an OpenAI-compatible HTTP server.

    Args:
        model: Model id on the server, e.g. ``llama3.1:8b``.
        base_url: Server root including ``/v1``, e.g. ``http://localhost:11434/v1``.
        name: Registry name reported in results.
        api_key: Optional bearer token.
        json_mode: Send ``response_format={"type": "json_object"}`` for schema requests.
            Turn off for servers that reject it.
        timeout_s: Request timeout in seconds.
        transport: httpx transport; inject ``httpx.MockTransport`` in tests.

    Report:
        Tool schemas are sent as OpenAI function tools and tool calls come back
        as ``{"name", "arguments"}`` dicts, the same shape every provider uses.
    """

    supports_tools = True

    def __init__(
        self,
        model: str,
        base_url: str,
        name: str = "openai_compat",
        api_key: str | None = None,
        json_mode: bool = True,
        timeout_s: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(model)
        self.name = name
        self.json_mode = json_mode
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s, transport=transport
        )

    def body(self, req: LLMRequest) -> dict[str, Any]:
        """The JSON body for one request."""
        messages = [{"role": "system", "content": req.system}] if req.system else []
        messages.append({"role": "user", "content": req.prompt})
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": req.max_tokens,
        }
        if req.temperature is not None:
            body["temperature"] = req.temperature
        if req.schema_name and self.json_mode:
            body["response_format"] = {"type": "json_object"}
        if req.tools:
            body["tools"] = [{"type": "function", "function": t} for t in req.tools]
        return body

    def _request(self, method: str, path: str, **kw: Any) -> dict[str, Any]:
        try:
            resp = self._client.request(method, path, **kw)
        except httpx.TimeoutException as e:
            raise ProviderFailure(LLMStatus.TIMEOUT, ErrorCode.E_PROVIDER_TIMEOUT, str(e)) from e
        except httpx.HTTPError as e:
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, str(e)
            ) from e
        if resp.status_code == 429:
            raise ProviderFailure(
                LLMStatus.RATE_LIMITED, ErrorCode.E_PROVIDER_RATE_LIMIT, resp.text
            )
        if resp.status_code >= 400:
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR,
                ErrorCode.E_PROVIDER_ERROR,
                f"HTTP {resp.status_code}: {resp.text}",
            )
        try:
            data = resp.json()
        except ValueError as e:
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, "non-JSON response body"
            ) from e
        if not isinstance(data, dict):
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, "response is not an object"
            )
        return data

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        data = self._request("POST", "/chat/completions", json=self.body(req))
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, "no choices in response"
            ) from e
        usage = data.get("usage") or {}
        meta: dict[str, Any] = {
            "tokens_in": int(usage.get("prompt_tokens", 0) or 0),
            "tokens_out": int(usage.get("completion_tokens", 0) or 0),
            "tool_calls": [_tool_call(c) for c in message.get("tool_calls") or []],
        }
        return str(message.get("content") or ""), meta

    def list_models(self) -> list[str]:
        """Model ids the server offers (``GET /models``)."""
        data = self._request("GET", "/models")
        return sorted(str(m["id"]) for m in data.get("data", []) if "id" in m)

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()


def _tool_call(call: dict[str, Any]) -> dict[str, Any]:
    fn = call.get("function") or {}
    raw = fn.get("arguments") or "{}"
    try:
        args = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except json.JSONDecodeError:
        args = {"_raw": raw}
    return {"id": call.get("id"), "name": fn.get("name"), "arguments": args}
