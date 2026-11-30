"""A desk-aware fake model for ``ILQS_PROVIDER=fake``, so the chat's main flows run with no keys.

It speaks the assistant's action protocol (``{"tool": ..., "args": ...}`` then
``{"final": ...}``): backtest requests call ``replay_strategy`` or
``run_monte_carlo`` (routed by ``ilqs.agents.router``), buy/sell/order requests
call ``draft_order`` at the desk's last price, "propose" or "new strategy"
calls ``propose_strategy`` with a fixed opening-range spec, and the closing narration quotes
only numbers from the tool output. Everything else gets the plain fake reply.
Labeled as a fake model in ``/health``; never used when a real provider is set.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from ilqs.agents.router import decide_backtest_route, is_backtest_request
from ilqs.core.models import MNQ, LLMRequest, Side
from ilqs.llm.base import FakeProvider

Quote = Callable[[], tuple[float | None, float | None]]

DATE_RE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
ORDER_RE = re.compile(r"\b(buy|long|sell|short|order|ticket|draft)\b", re.I)
PROPOSE_RE = re.compile(
    r"\b(propose\w*|new strateg(?:y|ies)|suggest a strategy|strategy idea)\b", re.I
)
LINE_RE = re.compile(r"^\[(user|assistant|tool [a-z_]+)\] ?(.*)$")
DEFAULT_DATE = "2025-03-14"
DEFAULT_STRATEGY = "trend_pullback"
STRATEGIES = ("trend_pullback", "vwap_trend", "noise_band", "orb", "prior_day")
PROPOSAL: dict[str, Any] = {
    "name": "assistant_orb",
    "version": 1,
    "description": "Opening range breakout long, one trade a day (proposed by the fake model).",
    "instrument": "MNQ",
    "bar_minutes": 5,
    "filters": ["minute_of_day >= 525", "minute_of_day < 660"],
    "entry": {
        "when": "close > or_high and prev(close) <= or_high",
        "side": "buy",
        "order": "limit",
        "price": "close",
    },
    "exit": {"stop_atr_mult": 1.5, "stop_clamp_ticks": [40.0, 160.0], "target_r": 2.0},
    "qty": 1,
    "max_trades_per_day": 1,
    "conditions": {"regime": "trend", "volatility": "any", "session": "rth", "notes": ""},
}


def last_turn(prompt: str) -> tuple[str, list[tuple[str, str]]]:
    """The last user message and the tool results after it, from the assistant's transcript."""
    user, tools = "", []
    for line in prompt.splitlines():
        m = LINE_RE.match(line)
        if not m:
            continue
        who, body = m.groups()
        if who == "user":
            user, tools = body, []
        elif who.startswith("tool "):
            tools.append((who.removeprefix("tool "), body))
    return user, tools


class DeskScriptProvider(FakeProvider):
    """``FakeProvider`` that drives the desk tools deterministically.

    Args:
        quote: Last price and ATR, for drafting a ticket.
    """

    def __init__(self, quote: Quote) -> None:
        super().__init__(model="fake-desk")
        self.quote = quote

    def _action(self, text: str) -> dict[str, Any] | None:
        """The one tool call a user message maps to, or None for a plain reply.

        Order: propose a strategy, then backtests (mode from
        ``ilqs.agents.router``), then order drafts.
        """
        low = text.lower()
        strategy = next(
            (s for s in STRATEGIES if s in low or s.replace("_", " ") in low), DEFAULT_STRATEGY
        )
        if PROPOSE_RE.search(text):
            return {"tool": "propose_strategy", "args": {"spec": PROPOSAL}}
        if is_backtest_request(text) or DATE_RE.search(text):
            if decide_backtest_route(text).mode == "monte_carlo":
                return {
                    "tool": "run_monte_carlo",
                    "args": {"strategy": strategy, "runs": 100, "seed": 7},
                }
            day = DATE_RE.search(text)
            return {
                "tool": "replay_strategy",
                "args": {"strategy": strategy, "date": day.group(1) if day else DEFAULT_DATE},
            }
        if ORDER_RE.search(text):
            return self._draft(Side.SELL if re.search(r"\b(sell|short)\b", low) else Side.BUY)
        return None

    def _draft(self, side: Side) -> dict[str, Any] | None:
        last, atr = self.quote()
        if last is None or atr is None:
            return None
        price = MNQ.round_to_tick(last)
        risk = max(MNQ.round_to_tick(1.5 * atr), 4 * MNQ.tick_size)
        return {
            "tool": "draft_order",
            "args": {
                "side": side.value,
                "qty": 1,
                "limit_price": price,
                "stop_loss": price - side.sign * risk,
                "take_profit": price + side.sign * 2 * risk,
                "note": "drafted by the fake model",
                "confidence": 0.6,
            },
        }

    @staticmethod
    def _narrate(name: str, body: str) -> str:
        try:
            result = json.loads(body)
        except json.JSONDecodeError:
            result = {}
        if not result.get("ok"):
            return f"The {name} tool failed: {result.get('error', 'unknown error')}"
        out = result.get("output") or {}
        if name == "draft_order":
            return "I drafted a limit order with a bracket. Review it before approving."
        if name == "propose_strategy":
            spec = out.get("spec") or {}
            return (
                f"Here is {spec.get('name', 'a strategy')} for you to confirm. "
                "Nothing is saved until you press Confirm."
            )
        summary = out.get("summary") or {}
        trades = summary.get("trades")
        label = "Monte Carlo" if name == "run_monte_carlo" else "Replay"
        noun = "trade" if trades == 1 else "trades"
        return f"{label} of {out.get('strategy', 'the strategy')} finished with {trades} {noun}."

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        if req.tag != "assistant":
            return super()._call(req)
        self.calls.append(req)
        user, tools = last_turn(req.prompt)
        if tools:
            name, body = tools[-1]
            return json.dumps({"final": self._narrate(name, body)}), {}
        action = self._action(user)
        if action is None:
            return super()._call(req)
        return json.dumps(action), {}
