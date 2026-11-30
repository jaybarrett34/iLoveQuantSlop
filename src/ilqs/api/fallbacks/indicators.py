"""Two backward-only indicators the fallbacks and the desk need (EMA, ATR)."""

from __future__ import annotations

from ilqs.core.models import Bar


def ema(values: list[float], n: int) -> list[float]:
    """Exponential moving average, seeded with the first value."""
    k = 2 / (n + 1)
    out: list[float] = []
    for v in values:
        out.append(v if not out else out[-1] + k * (v - out[-1]))
    return out


def atr(bars: list[Bar], n: int = 14) -> float | None:
    """Mean true range of the last ``n`` bars, or None with fewer than ``n + 1`` bars."""
    if len(bars) < n + 1:
        return None
    pairs = zip(bars[-n - 1 : -1], bars[-n:], strict=True)
    trs = [max(b.h - b.l, abs(b.h - p.c), abs(b.l - p.c)) for p, b in pairs]
    return sum(trs) / n
