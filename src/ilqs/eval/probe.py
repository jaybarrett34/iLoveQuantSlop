"""Side-arm instruments owned by eval: the masked date probe and the volatility question.

The main market-call prompts come from the llm package and are injected into the
runner. These two side questions are part of the experiment design itself, so
eval ships default builders for them (the runner accepts replacements). Both
answers are parsed from text by deterministic rules.

Report:
    Contamination probe (M2, evaluation; trade-tape research note 10, E1). The
    model sees a window with dates removed and prices rescaled to start at 100,
    and is asked which year it is from. If it names the true year far more often
    than chance, it recognises the data, which means it may have memorised what
    happened next. Feeds ``contamination.json``.
"""

from __future__ import annotations

import itertools
import math
import re

from ilqs.core.models import LLMRequest, Window
from ilqs.llm.base import extract_json

_YEAR = re.compile(r"\b(20[0-3]\d)\b")
_VOL = re.compile(r"\b(high|higher|above|low|lower|below)\b", re.IGNORECASE)
_PROBE_BARS = 120
_VOL_BARS = 60


def masked_bars_text(window: Window, max_bars: int = _PROBE_BARS) -> str:
    """The window's last bars with timestamps replaced by minute offsets and prices rescaled.

    Args:
        window: The decision window.
        max_bars: How many trailing bars to show.

    Returns:
        CSV text ``minute,open,high,low,close``; prices are scaled so the first
        shown open is 100.00. Volume is dropped because its level dates a series.
    """
    bars = window.bars[-max_bars:]
    if not bars:
        return "minute,open,high,low,close\n"
    base = bars[0].o or 1.0
    rows = ["minute,open,high,low,close"]
    for i, b in enumerate(bars):
        o, h, lo, c = (100.0 * x / base for x in (b.o, b.h, b.l, b.c))
        rows.append(f"{i - len(bars) + 1},{o:.3f},{h:.3f},{lo:.3f},{c:.3f}")
    return "\n".join(rows) + "\n"


def masked_probe_request(window: Window) -> LLMRequest:
    """Default masked-window date probe.

    Args:
        window: The window to disguise.

    Returns:
        A free-text request asking for a single year as JSON ``{"year": YYYY}``.
    """
    prompt = (
        "Below are one-minute bars of a US equity index future. Timestamps are removed and "
        "prices are rescaled so the first open is 100.\n"
        "<bars>\n" + masked_bars_text(window) + "</bars>\n"
        'Which calendar year are these bars from? Reply only with JSON: {"year": YYYY}.'
    )
    return LLMRequest(
        system="You are a careful market data analyst.",
        prompt=prompt,
        tag=f"probe|{window.window_id}",
    )


def vol_request(window: Window) -> LLMRequest:
    """Default volatility side question for one window.

    Args:
        window: The decision window (bars up to its end only).

    Returns:
        A free-text request asking whether the next hour will be more or less
        volatile than a typical hour, as JSON ``{"vol": "high" | "low"}``.
    """
    prompt = (
        "Below are recent one-minute bars of MNQ (micro Nasdaq-100 futures), newest last.\n"
        "<bars>\n" + masked_bars_text(window, _VOL_BARS) + "</bars>\n"
        "Will realized volatility over the next 60 minutes be above or below that of a typical "
        'hour for this market in this period? Reply only with JSON: {"vol": "high"} or '
        '{"vol": "low"}.'
    )
    return LLMRequest(
        system="You are a careful market data analyst.",
        prompt=prompt,
        tag=f"vol|{window.window_id}",
    )


def parse_year(text: str) -> int | None:
    """Parse a year guess from a reply.

    Args:
        text: Model reply; JSON ``{"year": ...}`` preferred, else the first 20xx in the text.

    Returns:
        The year, or None if none is found.
    """
    obj = extract_json(text)
    if obj is not None and "year" in obj:
        m = _YEAR.search(str(obj["year"]))
        if m:
            return int(m.group(1))
    m = _YEAR.search(text)
    return int(m.group(1)) if m else None


def parse_vol(text: str) -> str | None:
    """Parse a high/low volatility answer.

    Args:
        text: Model reply; JSON ``{"vol": ...}`` preferred, else the first high/low word.

    Returns:
        ``"high"``, ``"low"`` or None.
    """
    obj = extract_json(text)
    candidate = str(obj.get("vol", "")) if obj is not None else ""
    m = _VOL.search(candidate) or _VOL.search(text)
    if not m:
        return None
    return "high" if m.group(1).lower() in ("high", "higher", "above") else "low"


def trailing_realized_vol(window: Window, n_bars: int = _VOL_BARS) -> float | None:
    """Standard deviation of 1-minute log returns over the window's last ``n_bars`` bars.

    Uses only bars inside the window, so it is backward-looking by construction.

    Args:
        window: The window.
        n_bars: Look-back length in bars.

    Returns:
        The realized volatility, or None with fewer than 3 bars.
    """
    closes = [b.c for b in window.bars[-(n_bars + 1) :]]
    if len(closes) < 3:
        return None
    rets = [math.log(b / a) for a, b in itertools.pairwise(closes) if a > 0 and b > 0]
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    return math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1))
