"""Plain helpers for tests/llm (imported by tests and by conftest).

Unique module name so it cannot clash with other packages' helpers.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from ilqs.core.models import Bar, Window
from ilqs.llm.providers.claude_cli import RunOutput

T0 = datetime(2025, 3, 14, 13, 30, tzinfo=UTC)  # 08:30 CT


def make_window(
    bars: Sequence[Bar],
    features: dict[str, float] | None = None,
    window_id: str = "w-2025-03-14-0830",
    end: datetime | None = None,
) -> Window:
    """A Window over ``bars``; ``end`` defaults to the last bar's open time."""
    return Window(
        window_id=window_id,
        end=end or bars[-1].ts,
        bars=tuple(bars),
        features=features or {},
    )


def hand_bars(closes: Sequence[float], start: datetime = T0) -> list[Bar]:
    """Bars with o = previous close, h = max + 1, l = min - 1: every price is known by hand."""
    out: list[Bar] = []
    prev = closes[0]
    for i, c in enumerate(closes):
        o = prev
        out.append(Bar(ts=start + timedelta(minutes=i), o=o, h=max(o, c) + 1, l=min(o, c) - 1, c=c))
        prev = c
    return out


def envelope(
    result: str = "",
    structured: dict[str, Any] | None = None,
    is_error: bool = False,
    subtype: str = "success",
    usage: dict[str, int] | None = None,
) -> str:
    """A ``claude -p --output-format json`` envelope as the CLI prints it."""
    body: dict[str, Any] = {
        "type": "result",
        "subtype": subtype,
        "is_error": is_error,
        "result": result,
        "num_turns": 1,
        "total_cost_usd": 0.0,
        "usage": usage or {"input_tokens": 12, "output_tokens": 34},
    }
    if structured is not None:
        body["structured_output"] = structured
    return json.dumps(body)


class FakeRunner:
    """Stands in for ``subprocess_runner``. Replays queued outputs or raises queued errors."""

    def __init__(self, *outputs: RunOutput | Exception) -> None:
        self.outputs = list(outputs)
        self.calls: list[tuple[list[str], str]] = []

    def __call__(self, args: Sequence[str], stdin: str, timeout_s: float) -> RunOutput:
        self.calls.append((list(args), stdin))
        item = self.outputs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def ok_run(stdout: str) -> RunOutput:
    return RunOutput(returncode=0, stdout=stdout, stderr="")


def chat_response(content: str, **extra: Any) -> dict[str, Any]:
    """An OpenAI ``/chat/completions`` response body."""
    message = {"role": "assistant", "content": content, **extra}
    return {
        "choices": [{"index": 0, "message": message}],
        "usage": {"prompt_tokens": 21, "completion_tokens": 8},
    }


class FakeTransport(httpx.MockTransport):
    """``httpx`` transport that records requests and answers with a handler."""

    def __init__(self, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.requests: list[httpx.Request] = []

        def record(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return handler(request)

        super().__init__(record)

    def last_json(self) -> dict[str, Any]:
        body: dict[str, Any] = json.loads(self.requests[-1].content)
        return body


VALID_CALL = {
    "direction": "down",
    "confidence": 0.62,
    "horizon_minutes": 15,
    "rationale": "Lower highs under the 20 EMA.",
    "key_levels": [20010.25],
}
