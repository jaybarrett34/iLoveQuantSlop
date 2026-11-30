"""Hallucinated-number check: every number in a rationale must come from the window.

Report:
    Grounding check (hallucination). A model that says "price bounced off
    20,150 VWAP" when VWAP was 20,112 is making numbers up. Each number in the
    rationale is compared with values computed from the window: bar prices and
    price features within one tick, oscillators such as RSI within 0.5, other
    features within 1%, and a few derived distances (net change, range, distance
    from last close to each level). Unmatched numbers are flagged with
    ``E_HALLUCINATED_NUMBER`` and counted in the results.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from ilqs.core.models import MNQ, Bar, Window
from ilqs.llm.prompts import narrative_chunks

PRICE_FEATURE_PREFIXES = (
    "ema",
    "sma",
    "vwap",
    "prior_",
    "or_",
    "open",
    "high",
    "low",
    "close",
    "atr",
    "range",
    "level",
)
OSCILLATOR_PREFIXES = ("rsi", "stoch", "adx", "mfi", "cci", "willr")
OSCILLATOR_TOL = 0.5
PERCENT_TOL = 0.05
LOOKBACKS = (1, 5, 10, 15, 30, 60)

#: Numbers followed by one of these words are counts or periods, not values.
COUNT_UNITS = re.compile(
    r"\s*(?:-\s*)?(?:ema|sma|rsi|atr|period|periods|bars?|candles?|minutes?|mins?|hours?|hrs?|"
    r"days?|sessions?|ticks?|contracts?|times|x)\b",
    re.IGNORECASE,
)
CONFIDENCE_BEFORE = re.compile(r"(?:confidence|conf\.?)\s*(?:of|is|=|:)?\s*$", re.IGNORECASE)
NUMBER = re.compile(r"(?<![\w.:/-])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w:/]|-\d|\.\d)")


@dataclass(frozen=True)
class Mention:
    """One number found in text."""

    value: float
    percent: bool


@dataclass(frozen=True)
class Reference:
    """A value computed from the window and how close a quoted number must be."""

    value: float
    tol: float
    percent: bool = False  # True: matches only numbers written with "%"


def extract_numbers(text: str) -> list[Mention]:
    """Numbers in ``text`` that claim a value.

    Skips clock times (09:45), dates, ``t-5`` offsets, indicator names (ema20),
    counts and periods ("15 minutes", "20 EMA", "3 bars") and stated confidence.
    """
    out: list[Mention] = []
    for m in NUMBER.finditer(text):
        tail = text[m.end() :]
        if COUNT_UNITS.match(tail) or CONFIDENCE_BEFORE.search(text[: m.start()]):
            continue
        value = float(m.group().replace(",", ""))
        out.append(Mention(value, percent=tail.lstrip().startswith("%")))
    return out


def _feature_refs(features: dict[str, float], tick: float) -> tuple[list[Reference], list[float]]:
    refs: list[Reference] = []
    price_levels: list[float] = []
    for name, v in features.items():
        key = name.lower()
        if key.startswith(PRICE_FEATURE_PREFIXES):
            refs.append(Reference(abs(v), tick))
            price_levels.append(v)
        elif key.startswith(OSCILLATOR_PREFIXES):
            refs += [Reference(abs(v), OSCILLATOR_TOL), Reference(abs(v), OSCILLATOR_TOL, True)]
        else:
            refs.append(Reference(abs(v), max(0.01, 0.01 * abs(v))))
            refs.append(Reference(abs(100 * v), PERCENT_TOL, True))
    return refs, price_levels


def _span_refs(bars: Iterable[Bar], tick: float) -> list[Reference]:
    span = list(bars)
    if not span:
        return []
    hi, lo = max(b.h for b in span), min(b.l for b in span)
    change = span[-1].c - span[0].o
    pct = 100 * change / span[0].o if span[0].o else 0.0
    return [
        Reference(abs(change), tick),
        Reference(hi - lo, tick),
        Reference(abs(pct), PERCENT_TOL, True),
    ]


def reference_values(window: Window, tick: float = MNQ.tick_size) -> list[Reference]:
    """Every value a grounded rationale could quote for ``window``."""
    bars = window.bars
    refs = [Reference(p, tick) for b in bars for p in (b.o, b.h, b.l, b.c)]
    feature_refs, levels = _feature_refs(window.features, tick)
    refs += feature_refs
    if not bars:
        return refs
    last = bars[-1]
    window_extremes = (max(b.h for b in bars), min(b.l for b in bars))
    refs += [Reference(abs(last.c - lvl), tick) for lvl in (*levels, *window_extremes)]
    for n in LOOKBACKS:
        refs += _span_refs(bars[-n:], tick)
    for chunk in narrative_chunks(window):
        refs += _span_refs(chunk, tick)
    return refs


def numbers_check(rationale: str, window: Window, tick: float = MNQ.tick_size) -> list[float]:
    """Numbers in ``rationale`` that match no value computed from ``window``.

    Args:
        rationale: The model's free-text rationale.
        window: The window the model was shown.
        tick: Price tolerance; one MNQ tick by default.

    Returns:
        Unmatched numbers in the order they appear. Empty means grounded. A
        non-empty list is recorded with ``E_HALLUCINATED_NUMBER``.
    """
    refs = reference_values(window, tick)
    eps = 1e-9
    unmatched: list[float] = []
    for mention in extract_numbers(rationale):
        target = abs(mention.value)
        candidates = (r for r in refs if r.percent == mention.percent)
        if not any(abs(target - r.value) <= r.tol + eps for r in candidates):
            unmatched.append(mention.value)
    return unmatched
