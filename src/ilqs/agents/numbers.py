"""Post-check: every number in an assistant reply must trace to a tool result or the user.

A number in the reply counts as supported when some number in the allowed
sources equals it at the precision shown (``0.53`` matches ``0.5312``), or as a
percentage (``53%`` matches ``0.5312``), or in absolute value (``lost 120``
matches ``-120``). Dates and clock times must appear verbatim in a source.
List markers (``1.`` at line start) and digits glued to words (``ema20``,
``15m``, chunk ids) are not treated as claims.

When the turn fetched bars (``get_bars``) or indicators (``get_indicators``),
the reply is also run through ``ilqs.llm.checks.numbers_check`` on a window
built from them, so derived values a trader would quote (the range, the net
change, the distance from the last close to VWAP) count as grounded too.

Report:
    Hallucination control for the agent (M6 misinformation, M2 condition
    checks). The assistant may narrate numbers but never invent them; replies
    that state an unsupported number are flagged in the chat turn and logged.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

from pydantic import ValidationError

from ilqs.core.models import Bar, Window
from ilqs.llm.checks import extract_numbers, numbers_check

_LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.M)
_DATE_TIME = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{1,2}:\d{2}(?::\d{2})?)?|\b\d{1,2}:\d{2}(?::\d{2})?\b"
)
_NUMBER = re.compile(r"(?<![\w#.\-/])[-+]?\$?\d[\d,]*(?:\.\d+)?%?(?![\w/\-])")
_CITATION = re.compile(r"\[[^\[\]\s]+#\d+\]")
#: A number followed by one of these names an indicator period ("20 EMA", "5-minute"), not a value.
_PERIOD_TAIL = re.compile(
    r"\s*-?\s*(?:ema|sma|rsi|atr|vwap|period|periods|minutes?|mins?|min|second|seconds)\b", re.I
)


def extract_claims(text: str) -> list[str]:
    """Number, date and time tokens in ``text`` that read as claims.

    Skips list markers, citation ids (``[note#3]``) and indicator periods
    (``20 EMA``, ``5-minute``).
    """
    text = _LIST_MARKER.sub(" ", _CITATION.sub(" ", text))
    out = _DATE_TIME.findall(text)
    rest = _DATE_TIME.sub(" ", text)
    out += [m.group() for m in _NUMBER.finditer(rest) if not _PERIOD_TAIL.match(rest, m.end())]
    return [t.rstrip(".,") for t in out]


def _to_float(token: str) -> float | None:
    try:
        return float(token.replace("$", "").replace(",", "").rstrip("%"))
    except ValueError:
        return None


def _flatten(obj: Any, nums: set[float], strings: list[str]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, int | float):
        nums.add(float(obj))
    elif isinstance(obj, str):
        strings.append(obj)
        for tok in _NUMBER.findall(_DATE_TIME.sub(" ", obj)):
            if (v := _to_float(tok)) is not None:
                nums.add(v)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(k, nums, strings)
            _flatten(v, nums, strings)
    elif isinstance(obj, list | tuple | set):
        for v in obj:
            _flatten(v, nums, strings)
    else:
        _flatten(json.loads(json.dumps(obj, default=str)), nums, strings)


def _decimals(token: str) -> int:
    core = token.replace("$", "").replace(",", "").rstrip("%")
    return len(core.split(".", 1)[1]) if "." in core else 0


def _supported(token: str, nums: set[float], haystack: str) -> bool:
    if _DATE_TIME.fullmatch(token):
        return token in haystack
    v = _to_float(token)
    if v is None:
        return True
    v = abs(v)
    tol = 0.5 * 10 ** -_decimals(token) + 1e-9
    pct = token.endswith("%")
    return any(abs(abs(s) - v) <= tol or (pct and abs(abs(s) * 100 - v) <= tol) for s in nums)


def unsupported_numbers(text: str, sources: Iterable[Any]) -> list[str]:
    """Claims in ``text`` not supported by any of ``sources`` (tool outputs, user text).

    Args:
        text: The assistant's reply.
        sources: JSON-like values: tool outputs, user messages, context.

    Returns:
        Unsupported tokens in order of appearance, duplicates removed.
    """
    nums: set[float] = set()
    strings: list[str] = []
    for s in sources:
        _flatten(s, nums, strings)
    haystack = "\n".join(strings)
    out: list[str] = []
    for tok in extract_claims(text):
        if tok not in out and not _supported(tok, nums, haystack):
            out.append(tok)
    return out


_WINDOW_TOOLS = ("get_bars", "get_indicators")


def window_from_outputs(outputs: Iterable[tuple[str, Any]]) -> Window | None:
    """A ``Window`` from the bars and indicators tools returned this turn, or None.

    Args:
        outputs: ``(tool_name, output)`` pairs of successful calls.

    Returns:
        A window over every distinct bar returned (sorted by time) with the
        indicator values as features, or None when no bars were returned.
    """
    bars: dict[Any, Bar] = {}
    features: dict[str, float] = {}
    for name, out in outputs:
        if name not in _WINDOW_TOOLS or not isinstance(out, dict):
            continue
        for raw in out.get("bars") or []:
            try:
                bar = Bar.model_validate(raw)
            except ValidationError:
                continue
            bars[bar.ts] = bar
        for key, value in (out.get("indicators") or {}).items():
            if isinstance(value, int | float) and not isinstance(value, bool):
                features[str(key)] = float(value)
    if not bars:
        return None
    ordered = tuple(bars[k] for k in sorted(bars))
    return Window(window_id="assistant-turn", end=ordered[-1].ts, bars=ordered, features=features)


def grounding_flags(text: str, sources: Iterable[Any], window: Window | None = None) -> list[str]:
    """Ungrounded claims in ``text``: unsupported by ``sources`` and, if given, by ``window``.

    Args:
        text: The assistant's reply.
        sources: Tool outputs, user text and context.
        window: Bars and indicators seen this turn, for ``llm.checks.numbers_check``.

    Returns:
        Tokens to flag with ``E_HALLUCINATED_NUMBER``, in order of appearance.
    """
    flagged = unsupported_numbers(text, sources)
    if window is None or not flagged:
        return flagged
    unmatched = numbers_check(text, window)
    grounded = [m.value for m in extract_numbers(text)]
    for u in unmatched:
        grounded.remove(u)

    def window_supports(token: str) -> bool:
        v = _to_float(token)
        return v is not None and any(abs(v - g) <= 1e-9 for g in grounded)

    return [t for t in flagged if _DATE_TIME.fullmatch(t) or not window_supports(t)]
