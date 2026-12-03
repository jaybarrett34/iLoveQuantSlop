"""Deterministic pre-trade checks.

Each check is a small class with a ``name`` and ``evaluate(ticket, state)``.
``Guardrail`` runs all of them and returns a ``GuardrailVerdict``; a ticket may
only be sent when every check passes.

Report:
    The guardrail is the deterministic layer between the language model and
    the broker (risk and human oversight, M6). The model can draft a ticket,
    but these rules are plain code: position size, daily loss room, the 15:08
    CT flat time, a limit price near the market, a sane bracket, a permitted
    account kind and the execution switch. Each verdict is logged as an event
    in the desk run's ``events.jsonl``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

from ilqs.core.models import (
    MNQ,
    AccountInfo,
    AccountKind,
    BracketOrder,
    CheckResult,
    GuardrailVerdict,
    InstrumentSpec,
    OrderType,
)
from ilqs.core.settings import Settings
from ilqs.core.timeutil import CT, parse_hhmm, to_ct


class GuardState(BaseModel):
    """What the checks may look at besides the ticket.

    Attributes:
        now: Current time, timezone-aware.
        last_price: Last traded price, or None when no market data is in.
        atr: Current 1-minute ATR(14) in points, or None.
        position_qty: Signed open position.
        day_pnl_usd: Realized plus open P&L for the trading day.
        account: The account the ticket would go to.
        allow_execution: The ``TSX_ALLOW_EXECUTION`` switch.
        paper: True when the venue is the local paper broker, which sends
            nothing to an exchange and so does not need the live switch.
            Defaults to False so a caller that forgets it fails closed.
    """

    model_config = ConfigDict(frozen=True)

    now: datetime
    last_price: float | None = None
    atr: float | None = None
    position_qty: int = 0
    day_pnl_usd: float = 0.0
    account: AccountInfo | None = None
    allow_execution: bool = False
    paper: bool = False


class Check(ABC):
    """One rule. Subclasses set ``name`` and implement ``_evaluate``."""

    name: str = "check"

    @abstractmethod
    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        """Return (passed, reason)."""

    def evaluate(self, ticket: BracketOrder, state: GuardState) -> CheckResult:
        """Run the rule and wrap the answer in a ``CheckResult``.

        Args:
            ticket: The bracket order to check.
            state: Market, account and switch state.

        Returns:
            The named result with a human-readable reason.
        """
        passed, reason = self._evaluate(ticket, state)
        return CheckResult(name=self.name, passed=passed, reason=reason)


def risk_usd(ticket: BracketOrder, spec: InstrumentSpec = MNQ) -> float:
    """Dollars lost if the stop fills at its trigger, plus the round-turn cost.

    Args:
        ticket: The bracket order. Market tickets have no entry price and
            are treated as infinitely risky because the risk is unknown.
        spec: Instrument specification.

    Returns:
        Risk in USD for the whole ticket.
    """
    if ticket.price is None:
        return float("inf")
    stop_points = abs(ticket.price - ticket.stop_loss)
    return ticket.qty * (stop_points * spec.point_value + spec.cost_usd_round_turn)


class MaxPositionCheck(Check):
    """The position after a full fill may not exceed ``max_position`` contracts."""

    name = "max_position"

    def __init__(self, max_position: int) -> None:
        self.max_position = max_position

    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        after = state.position_qty + ticket.side.sign * ticket.qty
        ok = abs(after) <= self.max_position
        return ok, f"position after fill {after}, max {self.max_position}"


class DailyLossRoomCheck(Check):
    """The ticket's stop-out loss must fit inside the room left for the day."""

    name = "daily_loss_room"

    def __init__(self, daily_loss_limit_usd: float, spec: InstrumentSpec = MNQ) -> None:
        self.limit = daily_loss_limit_usd
        self.spec = spec

    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        room = self.limit + min(state.day_pnl_usd, 0.0)
        risk = risk_usd(ticket, self.spec)
        return risk <= room, f"risk ${risk:,.2f}, room ${room:,.2f}"


class MinutesToFlatCheck(Check):
    """No new tickets within ``min_minutes`` of the flat time, or before the 17:00 CT reopen.

    Topstep risk managers begin flattening at 15:08 CT and the market shuts
    from 15:10 to 17:00 CT, and from Friday 15:10 to Sunday 17:00.
    """

    name = "minutes_to_flat"
    REOPEN = parse_hhmm("17:00")

    def __init__(self, flat_by_ct: str = "15:08", min_minutes: float = 5.0) -> None:
        self.flat_by = parse_hhmm(flat_by_ct)
        self.min_minutes = min_minutes

    def minutes_to_flat(self, now: datetime) -> float | None:
        """Minutes until the next flat time, or None while the market is shut.

        Args:
            now: Any aware datetime.

        Returns:
            Minutes as a float, or None inside the closed gap.
        """
        ct = to_ct(now)
        t, wd = ct.time(), ct.weekday()
        closed = (
            wd == 5
            or (wd == 6 and t < self.REOPEN)
            or (wd == 4 and t >= self.flat_by)
            or (self.flat_by <= t < self.REOPEN)
        )
        if closed:
            return None
        day = ct.date() if t < self.flat_by else ct.date() + timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        flat = datetime.combine(day, self.flat_by, tzinfo=CT)
        return (flat - ct).total_seconds() / 60.0

    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        mins = self.minutes_to_flat(state.now)
        if mins is None:
            return False, "market closed or inside the 15:08 CT flatten window"
        return mins >= self.min_minutes, f"{mins:.0f} min to flat, need {self.min_minutes:.0f}"


class LimitNearLastCheck(Check):
    """A limit price must sit within ``max_atr`` ATRs of the last price."""

    name = "limit_near_last"

    def __init__(self, max_atr: float = 0.5) -> None:
        self.max_atr = max_atr

    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        if ticket.price is None:
            return False, "no limit price"
        if state.last_price is None or state.atr is None or state.atr <= 0:
            return False, "no last price or ATR yet"
        gap = abs(ticket.price - state.last_price)
        allowed = self.max_atr * state.atr
        return gap <= allowed, f"limit {gap:.2f} pts from last, allowed {allowed:.2f}"


class BracketSanityCheck(Check):
    """Limit entry, prices on the tick grid, stop distance between bounds.

    On a live gateway (not paper) both legs must be at least ``GATEWAY_MIN_TICKS``:
    TopstepX rejects tick brackets of 5 ticks or fewer.
    """

    name = "bracket_sanity"
    GATEWAY_MIN_TICKS = 6

    def __init__(
        self, spec: InstrumentSpec = MNQ, min_stop_ticks: float = 4, max_stop_ticks: float = 200
    ) -> None:
        self.spec = spec
        self.min_ticks = min_stop_ticks
        self.max_ticks = max_stop_ticks

    def _on_tick(self, price: float) -> bool:
        return abs(self.spec.round_to_tick(price) - price) < 1e-9

    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        if ticket.type is not OrderType.LIMIT or ticket.price is None:
            return False, "assistant tickets must be limit orders"
        prices = (ticket.price, ticket.stop_loss, ticket.take_profit)
        if not all(self._on_tick(p) for p in prices):
            return False, f"prices must be multiples of {self.spec.tick_size}"
        stop_ticks = abs(ticket.price - ticket.stop_loss) / self.spec.tick_size
        target_ticks = abs(ticket.take_profit - ticket.price) / self.spec.tick_size
        low = self.min_ticks if state.paper else max(self.min_ticks, self.GATEWAY_MIN_TICKS)
        bounds = f"{low:.0f} to {self.max_ticks:.0f}"
        if not low <= stop_ticks <= self.max_ticks:
            return False, f"stop {stop_ticks:.0f} ticks, allowed {bounds}"
        if not state.paper and target_ticks < self.GATEWAY_MIN_TICKS:
            return False, f"target {target_ticks:.0f} ticks; TopstepX needs at least {low:.0f}"
        return True, f"stop {stop_ticks:.0f} ticks, allowed {bounds}"


class AccountKindCheck(Check):
    """The account must be known, able to trade, and never live funded."""

    name = "account_kind"

    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        acct = state.account
        if acct is None:
            return False, "no account"
        if acct.kind is AccountKind.LIVE_FUNDED:
            return False, "live funded accounts are refused"
        if not acct.can_trade:
            return False, "account cannot trade"
        return True, f"{acct.kind.value} account"


class ExecutionSwitchCheck(Check):
    """Live venues need ``TSX_ALLOW_EXECUTION=1``; the local paper broker does not."""

    name = "execution_switch"

    def _evaluate(self, ticket: BracketOrder, state: GuardState) -> tuple[bool, str]:
        if state.paper:
            return True, "paper broker"
        if state.allow_execution:
            return True, "execution enabled"
        return False, "TSX_ALLOW_EXECUTION is off"


class Guardrail:
    """Runs every check. Construct from settings with ``Guardrail.from_settings``."""

    def __init__(self, checks: list[Check]) -> None:
        self.checks = checks

    @classmethod
    def from_settings(cls, settings: Settings, spec: InstrumentSpec = MNQ) -> Guardrail:
        """The standard rule set with limits taken from settings.

        Args:
            settings: Supplies max position, daily loss limit and flat time.
            spec: Instrument specification.

        Returns:
            A guardrail with all seven checks.
        """
        return cls(
            [
                MaxPositionCheck(settings.max_position),
                DailyLossRoomCheck(settings.daily_loss_limit_usd, spec),
                MinutesToFlatCheck(settings.flat_by_ct),
                LimitNearLastCheck(),
                BracketSanityCheck(spec),
                AccountKindCheck(),
                ExecutionSwitchCheck(),
            ]
        )

    def check(self, ticket: BracketOrder, state: GuardState) -> GuardrailVerdict:
        """Evaluate every rule; the verdict passes only if all pass.

        Args:
            ticket: The bracket order.
            state: Current desk state.

        Returns:
            The verdict with one ``CheckResult`` per rule.
        """
        return GuardrailVerdict.from_checks([c.evaluate(ticket, state) for c in self.checks])


__all__ = [
    "AccountKindCheck",
    "BracketSanityCheck",
    "Check",
    "DailyLossRoomCheck",
    "ExecutionSwitchCheck",
    "GuardState",
    "Guardrail",
    "LimitNearLastCheck",
    "MaxPositionCheck",
    "MinutesToFlatCheck",
    "risk_usd",
]
