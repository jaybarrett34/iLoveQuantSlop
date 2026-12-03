"""Account classification and the execution gate.

Topstep allows automation in Practice, Combine and Express Funded (XFA)
accounts and forbids it in the Live Funded Account. This module decides which
kind an account is and refuses anything that might be live money.

Report:
    Accountability and safety (M6). Classification fails closed: an account
    that the API marks as not simulated, or whose name is not recognised, is
    treated as live funded and refused. The refusal is code, not a prompt
    instruction, so no model output can get around it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import AccountInfo, AccountKind


@dataclass(frozen=True)
class NameRule:
    """A name pattern that identifies an account kind."""

    pattern: re.Pattern[str]
    kind: AccountKind


class AccountGuard:
    """Classifies accounts and refuses live funded ones.

    Order matters: live markers are checked first so that a name such as
    ``LFA-EXPRESS`` is never read as XFA.
    """

    RULES: tuple[NameRule, ...] = (
        NameRule(re.compile(r"\b(LFA|LIVE)\b|LIVE[-_ ]?FUNDED", re.I), AccountKind.LIVE_FUNDED),
        NameRule(re.compile(r"PRAC|PRACTICE", re.I), AccountKind.PRACTICE),
        NameRule(re.compile(r"XFA|EXPRESS", re.I), AccountKind.XFA),
        NameRule(
            re.compile(r"\d+K?TC\b|\d+K[A-Z]{1,3}TC\b|\bTC[-_]|COMBINE|\bS\d+[-_]", re.I),
            AccountKind.COMBINE,
        ),
    )

    def classify(self, name: str, simulated: bool | None) -> AccountKind:
        """Kind of account from its display name and the API ``simulated`` flag.

        Args:
            name: Account name as returned by ``Account/search``.
            simulated: The API's flag. ``False`` means real money.

        Returns:
            The kind. Unknown or non-simulated accounts are ``LIVE_FUNDED``.
        """
        if simulated is not True:
            return AccountKind.LIVE_FUNDED
        for rule in self.RULES:
            if rule.pattern.search(name):
                return rule.kind
        return AccountKind.LIVE_FUNDED

    def account_info(self, raw: dict[str, object]) -> AccountInfo:
        """Build ``AccountInfo`` from one ProjectX ``Account/search`` row.

        Args:
            raw: Row with ``id``, ``name``, ``balance``, ``canTrade``, ``simulated``.

        Returns:
            The classified account.
        """
        name = str(raw.get("name", ""))
        sim = raw.get("simulated")
        balance = raw.get("balance", 0.0)
        return AccountInfo(
            account_id=str(raw.get("id", "")),
            name=name,
            kind=self.classify(name, sim if isinstance(sim, bool) else None),
            balance=float(balance) if isinstance(balance, int | float) else 0.0,
            can_trade=bool(raw.get("canTrade", False)),
        )

    @staticmethod
    def refuse_live(account: AccountInfo | None) -> AccountInfo:
        """Raise unless the account exists and is not live funded.

        Args:
            account: The target account.

        Returns:
            The same account, for chaining.

        Raises:
            IlqsError: ``E_ACCOUNT_FORBIDDEN``.
        """
        if account is None:
            raise IlqsError(ErrorCode.E_ACCOUNT_FORBIDDEN, "no account selected")
        if account.kind is AccountKind.LIVE_FUNDED:
            raise IlqsError(
                ErrorCode.E_ACCOUNT_FORBIDDEN,
                "automation is never allowed on a live funded account",
                kind=account.kind.value,
            )
        return account


class ExecutionGate:
    """Every order-sending path calls ``require`` first.

    Args:
        allow_execution: The ``TSX_ALLOW_EXECUTION`` switch.
        live: True when orders would reach a real broker. The local paper
            broker sends nothing anywhere, so it only needs a permitted account.
    """

    def __init__(self, allow_execution: bool, live: bool) -> None:
        self.allow_execution = allow_execution
        self.live = live

    def require(self, account: AccountInfo | None) -> None:
        """Raise unless sending is permitted.

        Args:
            account: The target account.

        Raises:
            IlqsError: ``E_EXECUTION_DISABLED`` when live and the switch is off,
                ``E_ACCOUNT_FORBIDDEN`` for a missing or live funded account.
        """
        if self.live and not self.allow_execution:
            raise IlqsError(
                ErrorCode.E_EXECUTION_DISABLED,
                "order sending is disabled; set TSX_ALLOW_EXECUTION=1",
            )
        AccountGuard.refuse_live(account)
