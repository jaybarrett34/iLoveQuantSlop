"""Risk critic: a second pass over a drafted ticket that can only reduce risk.

The critic produces ``CriticProposal``s from three sources, applied in order:
deterministic caps (quantity, widest stop), a key-level rule (a target beyond
a nearby level is pulled to one tick inside it), and an optional LLM opinion.
``apply_conservative`` applies each proposal under rules enforced in code, so
no proposal, however wrong, can increase risk:

- quantity can only go down (to at least 1; asking for 0 or less is a veto);
- the stop can only move toward the entry, and stays at least one tick away;
- the target can only move toward the entry, and stays at least one tick away;
- side, entry price, order type and client id never change;
- a veto removes the ticket.

A proposed change that would loosen risk is ignored and noted.

Report:
    Multi-agent sequential chain (M5) with human oversight (M6): analyst
    drafts, critic tightens, deterministic guardrail checks, human clicks.
    The "only more conservative" property is checked by a hypothesis test over
    arbitrary tickets and arbitrary critic proposals.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ilqs.agents.prompts import CRITIC_PROMPT, CRITIC_SYSTEM
from ilqs.core.errors import ErrorCode
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import MNQ, BracketOrder, InstrumentSpec, LLMRequest, LLMStatus, Side
from ilqs.llm.base import LLMProvider, extract_json

_log = get_logger("agents.critic")

MAX_PRICE = 1e9  # anything beyond is not a price (and would overflow tick rounding)


class CriticProposal(BaseModel):
    """What a critic suggests. Values are suggestions; ``apply_conservative`` decides."""

    model_config = ConfigDict(extra="ignore")

    action: Literal["approve", "reduce", "veto"] = "approve"
    qty: int | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    reason: str = ""


class CriticVerdict(BaseModel):
    """The outcome: the (possibly tightened) ticket, or a veto."""

    model_config = ConfigDict(frozen=True)

    original: BracketOrder
    ticket: BracketOrder | None
    vetoed: bool
    changes: list[str] = Field(default_factory=list)
    ignored: list[str] = Field(default_factory=list)
    reason: str = ""


def risk_ticks(t: BracketOrder, spec: InstrumentSpec = MNQ) -> float:
    """Distance from entry to stop, in ticks (0 for a market order)."""
    return 0.0 if t.price is None else abs(t.price - t.stop_loss) / spec.tick_size


def reward_ticks(t: BracketOrder, spec: InstrumentSpec = MNQ) -> float:
    """Distance from entry to target, in ticks (0 for a market order)."""
    return 0.0 if t.price is None else abs(t.take_profit - t.price) / spec.tick_size


class _Tightener:
    """Moves one bracket leg toward the entry, never away, recording what happened."""

    def __init__(self, entry: float, spec: InstrumentSpec) -> None:
        self.entry = entry
        self.spec = spec
        self.changes: list[str] = []
        self.ignored: list[str] = []

    def leg(self, label: str, old: float, new: float | None, sign: int) -> float:
        """``new`` if it is closer to the entry than ``old`` on the same side, else ``old``.

        ``sign`` is +1 when the leg sits above the entry, -1 when below. A move
        to within one tick of the entry (or across it) is clamped to one tick.
        """
        if new is None:
            return old
        if not math.isfinite(new) or abs(new) > MAX_PRICE:
            self.ignored.append(f"{label} {new} is not a price")
            return old
        tick = self.spec.tick_size
        candidate = self.spec.round_to_tick(new)
        dist_old = (old - self.entry) * sign
        if (candidate - self.entry) * sign < tick:
            candidate = self.spec.round_to_tick(self.entry + sign * tick)
        if (candidate - self.entry) * sign >= dist_old:
            if candidate != old:
                self.ignored.append(f"{label} {new} is not closer to entry than {old}")
            return old
        self.changes.append(f"{label} {old} -> {candidate}")
        return candidate


def _veto(ticket: BracketOrder, reason: str) -> CriticVerdict:
    return CriticVerdict(original=ticket, ticket=None, vetoed=True, reason=reason)


def apply_conservative(
    ticket: BracketOrder,
    proposal: CriticProposal,
    spec: InstrumentSpec = MNQ,
    max_qty: int | None = None,
) -> CriticVerdict:
    """Apply ``proposal`` to ``ticket`` but never increase risk.

    Args:
        ticket: A limit or stop bracket with a price.
        proposal: The critic's suggestion.
        spec: Instrument, for tick rounding.
        max_qty: Optional hard cap applied on top of the proposal.

    Returns:
        A verdict whose ticket (when not vetoed) has qty, stop distance and target
        distance each less than or equal to the original's, on the same side.
    """
    if ticket.price is None:
        return _veto(ticket, "market orders are not allowed")
    if proposal.action == "veto" or (proposal.qty is not None and proposal.qty < 1):
        return _veto(ticket, proposal.reason or "vetoed")
    t = _Tightener(ticket.price, spec)
    qty = ticket.qty
    if proposal.qty is not None and proposal.qty > qty:
        t.ignored.append(f"qty {proposal.qty} would increase size")
    for cap, label in ((proposal.qty, "critic"), (max_qty, "desk cap")):
        if cap is not None and max(1, cap) < qty:
            t.changes.append(f"qty {qty} -> {max(1, cap)} ({label})")
            qty = max(1, cap)
    stop_sign, target_sign = (-1, 1) if ticket.side is Side.BUY else (1, -1)
    stop = t.leg("stop", ticket.stop_loss, proposal.stop_loss, stop_sign)
    target = t.leg("target", ticket.take_profit, proposal.take_profit, target_sign)
    raw = {**ticket.model_dump(), "qty": qty, "stop_loss": stop, "take_profit": target}
    new = BracketOrder.model_validate(raw)  # re-run the bracket invariants
    return CriticVerdict(
        original=ticket,
        ticket=new,
        vetoed=False,
        changes=t.changes,
        ignored=t.ignored,
        reason=proposal.reason,
    )


def level_proposal(
    ticket: BracketOrder, levels: Iterable[float], spec: InstrumentSpec = MNQ
) -> CriticProposal:
    """Pull the target to one tick inside the nearest key level between entry and target.

    A long whose target sits above a prior-day high, for example, is more
    likely to stall at that high, so the target moves to one tick below it.

    Args:
        ticket: The drafted bracket.
        levels: Key price levels (prior-day high/low, VWAP, opening range).
        spec: Instrument, for the tick size.

    Returns:
        A ``reduce`` proposal with a new target, or ``approve`` when no level is in the way.
    """
    if ticket.price is None:
        return CriticProposal()
    entry, sign = ticket.price, (1 if ticket.side is Side.BUY else -1)
    reach = (ticket.take_profit - entry) * sign
    between = [
        lv for lv in levels if math.isfinite(lv) and spec.tick_size < (lv - entry) * sign < reach
    ]
    if not between:
        return CriticProposal()
    nearest = min(between, key=lambda lv: (lv - entry) * sign)
    target = nearest - sign * spec.tick_size
    return CriticProposal(
        action="reduce", take_profit=target, reason=f"target beyond key level {nearest}"
    )


def chain(
    ticket: BracketOrder,
    proposals: Iterable[CriticProposal],
    spec: InstrumentSpec = MNQ,
    max_qty: int | None = None,
) -> CriticVerdict:
    """Apply proposals one after another; each step can only tighten the last.

    Args:
        ticket: The drafted bracket.
        proposals: In order of application.
        spec: Instrument, for tick rounding.
        max_qty: Hard quantity cap, applied at every step.

    Returns:
        The combined verdict against the original ticket.
    """
    current, changes, ignored, reasons = ticket, [], [], []
    for p in proposals:
        v = apply_conservative(current, p, spec, max_qty)
        if v.vetoed or v.ticket is None:
            return _veto(ticket, v.reason)
        current = v.ticket
        changes += v.changes
        ignored += v.ignored
        reasons += [v.reason] if v.reason and v.changes else []
    return CriticVerdict(
        original=ticket,
        ticket=current,
        vetoed=False,
        changes=changes,
        ignored=ignored,
        reason="; ".join(reasons),
    )


class RiskCritic:
    """Second pass over drafted tickets.

    Args:
        provider: Optional LLM critic; without one only the deterministic rules apply.
        max_qty: Hard quantity cap (e.g. ``settings.max_position``).
        max_risk_ticks: Veto tickets whose stop is further than this from entry.
        spec: Instrument for tick rounding.

    Report:
        The risk-critic agent in the analyst -> critic -> guardrail -> human chain
        (M5 multi-agent, M6 oversight). Its power is one-directional by
        construction: it can only shrink or kill a trade.
    """

    def __init__(
        self,
        provider: LLMProvider | None = None,
        max_qty: int | None = None,
        max_risk_ticks: float | None = None,
        spec: InstrumentSpec = MNQ,
    ) -> None:
        self.provider = provider
        self.max_qty = max_qty
        self.max_risk_ticks = max_risk_ticks
        self.spec = spec

    def propose(
        self, ticket: BracketOrder, context: Mapping[str, Any] | None = None
    ) -> CriticProposal:
        """Ask the LLM critic; an unusable answer means "approve" (the rules still apply)."""
        if self.provider is None:
            return CriticProposal(action="approve", reason="no LLM critic configured")
        prompt = CRITIC_PROMPT.substitute(
            ticket=ticket.model_dump_json(), context=json.dumps(dict(context or {}), default=str)
        )
        res = self.provider.complete(LLMRequest(system=CRITIC_SYSTEM, prompt=prompt, tag="critic"))
        if res.status is not LLMStatus.OK:
            _log.warning("critic call failed", status=str(res.status), error_code=res.error_code)
            return CriticProposal(action="approve", reason=f"critic unavailable ({res.status})")
        try:
            return CriticProposal.model_validate(res.parsed or extract_json(res.text) or {})
        except ValidationError:
            log_error(
                _log, ErrorCode.E_PARSE_SCHEMA, "critic reply unparseable", text=res.text[:200]
            )
            return CriticProposal(action="approve", reason="critic reply unparseable")

    def review(
        self, ticket: BracketOrder, context: Mapping[str, Any] | None = None
    ) -> CriticVerdict:
        """Deterministic veto, the key-level rule, then the LLM proposal, all conservative.

        Args:
            ticket: The drafted bracket.
            context: Optional desk context; ``levels`` (a list of prices) feeds the
                key-level rule, everything is shown to the LLM critic.

        Returns:
            The verdict.
        """
        if self.max_risk_ticks is not None and risk_ticks(ticket, self.spec) > self.max_risk_ticks:
            return _veto(ticket, f"stop is wider than {self.max_risk_ticks} ticks")
        levels = [float(x) for x in (context or {}).get("levels", [])]
        proposals = [level_proposal(ticket, levels, self.spec), self.propose(ticket, context)]
        return chain(ticket, proposals, self.spec, self.max_qty)
