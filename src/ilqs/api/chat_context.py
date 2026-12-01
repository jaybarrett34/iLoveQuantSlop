"""What the assistant sees about the app on each turn: the desk, the chart and the open tab.

Every value comes from desk or store state, never from the model, so numbers the model
repeats from here are grounded. Kept small: the last ``RECENT_BARS`` bars, not the session.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from ilqs.core.models import Bar

if TYPE_CHECKING:
    from ilqs.api.context import AppContext
    from ilqs.api.schemas import ChatRequest

RECENT_BARS = 30
RECENT_EVENTS = 40
DEFAULT_EMAS = (9, 20, 50)


def ema(values: Sequence[float], length: int) -> float | None:
    """Exponential moving average of ``values`` (seeded with the first value)."""
    if length < 1 or len(values) < length:
        return None
    k = 2 / (length + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return round(out, 2)


def resample(bars: Sequence[Bar], minutes: int) -> list[Bar]:
    """Group 1-minute bars into ``minutes`` buckets aligned to the clock."""
    if minutes <= 1:
        return list(bars)
    out: list[Bar] = []
    for b in bars:
        start = b.ts.replace(minute=b.ts.minute - b.ts.minute % minutes, second=0, microsecond=0)
        if out and out[-1].ts == start:
            p = out[-1]
            out[-1] = p.model_copy(
                update={
                    "h": max(p.h, b.h),
                    "l": min(p.l, b.l),
                    "c": b.c,
                    "v": p.v + b.v,
                }
            )
        else:
            out.append(b.model_copy(update={"ts": start}))
    return out


def _bar_row(b: Bar) -> dict[str, Any]:
    return {"ts": b.ts.isoformat(), "o": b.o, "h": b.h, "l": b.l, "c": b.c}


def desk_view(c: AppContext, req: ChatRequest) -> dict[str, Any]:
    """Clock, chart, indicators, position and orders, as the trader sees them."""
    desk = c.desk
    state = desk.state()
    tf = req.chart.timeframe if req.chart else "1m"
    lengths = (req.chart.emas if req.chart and req.chart.emas else list(DEFAULT_EMAS))[:6]
    bars = resample(list(desk.bars), 5 if tf == "5m" else 1)
    closes = [b.c for b in bars]
    return {
        "now": desk.now().isoformat(),
        "mode": "live" if desk.live else "practice",
        "feed": c.services.components.get("market", ""),
        "timeframe": tf,
        "last_price": state.last_price,
        "recent_bars": [_bar_row(b) for b in bars[-RECENT_BARS:]],
        "emas": {str(n): ema(closes, n) for n in lengths},
        "position": {"qty": state.position_qty, "avg": state.position_avg},
        "working_orders": [o.model_dump(mode="json") for o in state.working],
        "day_pnl_usd": state.day_pnl_usd,
        "auto_approve": state.auto_approve,
    }


def _strategies(c: AppContext) -> list[dict[str, Any]]:
    return [s.model_dump(mode="json") for s in c.services.strategies.list()][:20]


def _results(c: AppContext) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in c.services.results.names()[:12]:
        doc = c.services.results.get(name)
        out[name] = (
            doc.get("summary")
            or doc.get("stats")
            or {k: v for k, v in doc.items() if isinstance(v, int | float | str)}
        )
    return out


def _journal(c: AppContext) -> list[dict[str, Any]]:
    events = c.desk.events.events[-RECENT_EVENTS:]
    return [{"ts": e.ts.isoformat(), "event": e.event, **e.payload} for e in events]


SCOPE_EXTRAS = {"strategies": _strategies, "results": _results, "journal": _journal}


def build(c: AppContext, req: ChatRequest) -> dict[str, Any]:
    """The full context dict for one turn (``scope`` is read and removed by the assistant)."""
    out: dict[str, Any] = {"scope": req.scope, **desk_view(c, req)}
    if req.strategy:
        out["selected_strategy"] = req.strategy
    extra = SCOPE_EXTRAS.get(req.scope)
    if extra is not None:
        try:
            out[req.scope] = extra(c)
        except Exception as e:  # a broken store must not block the chat
            out[req.scope] = {"error": str(e)[:200]}
    return out
