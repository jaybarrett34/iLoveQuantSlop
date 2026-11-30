"""Pick the backtest mode from what the user wrote: prior data or Monte Carlo.

The Backtest tab has no mode buttons, so the request decides. Rules, in order:

1. Explicit words win. Monte Carlo words ("monte carlo", "simulate", "random",
   "synthetic", "bootstrap") versus prior-data words ("replay", "history",
   "historical", "backtest on", a date such as ``2025-03-14``, "March 14",
   "yesterday", "last Friday").
2. Otherwise context: a date or session in ``context`` means prior data;
   asking about robustness or the distribution of outcomes means Monte Carlo.
3. Anything still ambiguous (both sides, or neither) goes to the optional LLM
   tie-break; without a provider, or if it answers badly, the default is
   prior data, the cheaper and more literal reading.

Report:
    Agent routing as a workflow, not an autonomous decision (M5): deterministic
    rules first, the LLM only to break ties, and every decision records which
    rule fired. Tested on genuinely different phrasings.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from ilqs.agents.prompts import ROUTER_PROMPT, ROUTER_SYSTEM
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import LLMProvider, extract_json

BacktestMode = Literal["prior_data", "monte_carlo"]
DEFAULT_MODE: BacktestMode = "prior_data"

_MONTHS = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_WEEKDAYS = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"

MC_EXPLICIT = re.compile(
    r"\bmonte[\s-]?carlo\b|\bsimulat\w*|\brandom\w*|\bsynthetic\b|\bbootstrap\w*|\bmc\b", re.I
)
PRIOR_EXPLICIT = re.compile(
    r"\breplay\w*|\bhistor\w*|\bprior data\b|\breal data\b|\bpast (?:data|sessions?|days?|weeks?)\b"
    r"|\byesterday\b|\blast (?:week|month|session|" + _WEEKDAYS + r")\b|\bon " + _WEEKDAYS + r"\b",
    re.I,
)
DATE = re.compile(
    r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b"
    r"|\b"
    + _MONTHS
    + r"\.?\s+\d{1,2}(?:st|nd|rd|th)?\b|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?"
    + _MONTHS
    + r"\b",
    re.I,
)
ROBUSTNESS = re.compile(
    r"\brobust\w*|\bdistribution\b|\bhow often\b|\bluck\w*|\bvarian\w*|\bworst[\s-]case\b|\bodds\b"
    r"|\bconfidence interval\b|\bspread of outcomes\b|\bmany (?:runs|sessions|times)\b"
    r"|\bstress[\s-]?test\w*|\bovercurve|\boverfit\w*|\bfragil\w*",
    re.I,
)


BACKTEST_INTENT = re.compile(
    r"\bback[\s-]?test\w*|\breplay\w*|\bmonte[\s-]?carlo\b|\bsimulat\w*|\bbootstrap\w*"
    r"|\bstress[\s-]?test\w*|\brobust\w*|\boverfit\w*"
    r"|\b(?:run|test|try)\b.{0,40}\bstrateg(?:y|ies)\b",
    re.I,
)


def is_backtest_request(user_text: str) -> bool:
    """True when the user is asking to run a strategy (replay, backtest, Monte Carlo)."""
    return BACKTEST_INTENT.search(user_text) is not None


class RouteDecision(BaseModel):
    """A routing decision and the rule that made it."""

    model_config = ConfigDict(frozen=True)

    mode: BacktestMode
    rule: Literal["explicit", "context", "llm", "default"]
    reason: str

    @property
    def firm(self) -> bool:
        """True when a deterministic rule (explicit words or context) decided."""
        return self.rule in ("explicit", "context")


def _context_has_date(context: Mapping[str, Any] | None) -> bool:
    if not context:
        return False
    return any(context.get(k) for k in ("date", "session", "session_date", "start", "end"))


def _llm_tiebreak(
    provider: LLMProvider, text: str, context: Mapping[str, Any] | None
) -> BacktestMode | None:
    ctx = ", ".join(f"{k}={v}" for k, v in (context or {}).items()) or "none"
    res = provider.complete(
        LLMRequest(
            system=ROUTER_SYSTEM,
            prompt=ROUTER_PROMPT.substitute(text=text, context=ctx),
            tag="router",
        )
    )
    if res.status is not LLMStatus.OK:
        return None
    obj = res.parsed or extract_json(res.text)
    mode = str(obj.get("mode", "")).strip().lower() if obj else res.text.strip().strip('"').lower()
    return mode if mode in ("prior_data", "monte_carlo") else None  # type: ignore[return-value]


def decide_backtest_route(
    user_text: str, context: Mapping[str, Any] | None = None, provider: LLMProvider | None = None
) -> RouteDecision:
    """Full decision with the rule that fired. See the module docstring for the rules."""
    mc = MC_EXPLICIT.search(user_text)
    prior = PRIOR_EXPLICIT.search(user_text) or DATE.search(user_text)
    if mc and not prior:
        return RouteDecision(mode="monte_carlo", rule="explicit", reason=f"said '{mc.group(0)}'")
    if prior and not mc:
        return RouteDecision(mode="prior_data", rule="explicit", reason=f"said '{prior.group(0)}'")
    if not (mc and prior):
        dated = _context_has_date(context)
        robust = ROBUSTNESS.search(user_text)
        if dated and not robust:
            return RouteDecision(
                mode="prior_data", rule="context", reason="a date or session is in context"
            )
        if robust and not dated:
            return RouteDecision(
                mode="monte_carlo", rule="context", reason=f"asked about '{robust.group(0)}'"
            )
    if provider is not None:
        mode = _llm_tiebreak(provider, user_text, context)
        if mode is not None:
            return RouteDecision(mode=mode, rule="llm", reason="ambiguous; LLM tie-break")
    return RouteDecision(
        mode=DEFAULT_MODE, rule="default", reason="ambiguous; defaulted to prior data"
    )


def route_backtest(
    user_text: str, context: Mapping[str, Any] | None = None, provider: LLMProvider | None = None
) -> BacktestMode:
    """``"prior_data"`` or ``"monte_carlo"`` for a backtest request.

    Args:
        user_text: What the user typed.
        context: App state, e.g. ``{"date": "2025-03-14"}`` or ``{"session": "rth"}``.
        provider: Optional LLM used only when the rules cannot decide.

    Returns:
        The backtest mode.
    """
    return decide_backtest_route(user_text, context, provider).mode
