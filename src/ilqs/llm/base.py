"""The provider contract every model backend implements.

A provider turns an ``LLMRequest`` into an ``LLMResult``. It never raises for
model or network problems: those come back as a result with a non-OK status and
an error code, so experiments can count failures instead of crashing.

Report:
    One interface for every model is what lets the same experiment run on
    Claude, Gemini or a local model and compare them fairly. The model is
    swappable; the tools, prompts, checks and statistics are ours.
"""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ValidationError

from ilqs.core.errors import ErrorCode
from ilqs.core.models import (
    LLMRequest,
    LLMResult,
    LLMStatus,
    MarketCall,
    ReviewScores,
    StrategySpec,
    TradeReview,
)

SCHEMAS: dict[str, type[BaseModel]] = {
    "MarketCall": MarketCall,
    "StrategySpec": StrategySpec,
    "TradeReview": TradeReview,
    "ReviewScores": ReviewScores,
}


def schema_for(name: str | None) -> type[BaseModel] | None:
    return SCHEMAS.get(name) if name else None


def json_schema(name: str) -> dict[str, Any]:
    model = SCHEMAS[name]
    return model.model_json_schema()


def extract_json(text: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of model text (handles ```json fences and prose)."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        text = text.rsplit("```", 1)[0]
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
                    return obj if isinstance(obj, dict) else None
        start = text.find("{", start + 1)
    return None


class LLMProvider(ABC):
    """Base class. Subclasses implement ``_call``; validation and timing live here."""

    name: str = "base"
    supports_temperature: bool = True
    supports_tools: bool = False

    def __init__(self, model: str) -> None:
        self.model = model

    @abstractmethod
    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        """Return (raw_text, meta). meta may hold tokens_in, tokens_out, tool_calls, parsed.

        Raise ``ProviderFailure`` for model or transport errors.
        """

    def complete(self, req: LLMRequest) -> LLMResult:
        t0 = time.perf_counter()
        try:
            text, meta = self._call(req)
        except ProviderFailure as e:
            return LLMResult(
                provider=self.name,
                model=self.model,
                status=e.status,
                latency_ms=(time.perf_counter() - t0) * 1000,
                error_code=str(e.code),
                error_detail=e.detail[:500],
            )
        latency = (time.perf_counter() - t0) * 1000
        parsed: dict[str, Any] | None = meta.get("parsed")
        status = LLMStatus.OK
        error_code = None
        detail = None
        model_cls = schema_for(req.schema_name)
        if model_cls is not None:
            candidate = parsed if parsed is not None else extract_json(text)
            try:
                parsed = model_cls.model_validate(candidate).model_dump(mode="json")
            except ValidationError as e:
                parsed, status = None, LLMStatus.PARSE_ERROR
                error_code, detail = str(ErrorCode.E_PARSE_SCHEMA), str(e)[:500]
        return LLMResult(
            provider=self.name,
            model=self.model,
            status=status,
            text=text,
            parsed=parsed,
            tool_calls=meta.get("tool_calls", []),
            latency_ms=latency,
            tokens_in=int(meta.get("tokens_in", 0)),
            tokens_out=int(meta.get("tokens_out", 0)),
            error_code=error_code,
            error_detail=detail,
        )


class ProviderFailure(Exception):  # noqa: N818  (shared contract name)
    def __init__(self, status: LLMStatus, code: ErrorCode, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}")
        self.status = status
        self.code = code
        self.detail = detail


class FakeProvider(LLMProvider):
    """Deterministic stand-in for tests and for running the app before keys exist.

    Responses are scripted by schema name. Unscripted requests get a reply derived
    from a hash of the prompt, so the same prompt always yields the same answer.
    """

    name = "fake"

    def __init__(self, model: str = "fake-1", scripted: dict[str, list[str]] | None = None) -> None:
        super().__init__(model)
        self.scripted = {k: list(v) for k, v in (scripted or {}).items()}
        self.calls: list[LLMRequest] = []

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        self.calls.append(req)
        key = req.schema_name or "text"
        if self.scripted.get(key):
            return self.scripted[key].pop(0), {}
        h = int(hashlib.sha256(req.prompt.encode()).hexdigest(), 16)
        if req.schema_name == "MarketCall":
            direction = ["up", "down", "flat"][h % 3]
            conf = 0.5 + (h % 40) / 100
            body = {
                "direction": direction,
                "confidence": conf,
                "horizon_minutes": 15,
                "rationale": "Deterministic fake call.",
                "key_levels": [],
            }
            return json.dumps(body), {"tokens_in": len(req.prompt) // 4, "tokens_out": 40}
        return f"fake reply {h % 1000}", {"tokens_in": len(req.prompt) // 4, "tokens_out": 5}
