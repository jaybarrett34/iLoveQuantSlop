"""Builders for guardrail tests: a passing baseline ticket and state, varied one field at a time."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from ilqs.core.models import AccountInfo, AccountKind, BracketOrder, Side
from ilqs.guardrail.checks import GuardState

# Friday 2025-03-14 10:00 CT (15:00 UTC): mid-session, 308 minutes before the 15:08 CT flat.
MIDDAY = datetime(2025, 3, 14, 15, 0, tzinfo=UTC)
LAST = 20_000.0
ATR = 8.0  # points; 0.5 ATR = 4 points of room for the limit


def account(kind: AccountKind = AccountKind.PRACTICE, can_trade: bool = True) -> AccountInfo:
    return AccountInfo(
        account_id="1", name="PRAC-1", kind=kind, balance=50_000.0, can_trade=can_trade
    )


def ticket(**over: Any) -> BracketOrder:
    """A 1-lot buy limit 1 point under the last price, 10 point stop, 20 point target."""
    base: dict[str, Any] = {
        "client_id": "t-1",
        "side": Side.BUY,
        "qty": 1,
        "price": LAST - 1,
        "stop_loss": LAST - 11,
        "take_profit": LAST + 19,
    }
    return BracketOrder(**{**base, **over})


def state(**over: Any) -> GuardState:
    """Paper venue, flat, no loss today, practice account, market data present."""
    base: dict[str, Any] = {
        "now": MIDDAY,
        "last_price": LAST,
        "atr": ATR,
        "position_qty": 0,
        "day_pnl_usd": 0.0,
        "account": account(),
        "allow_execution": False,
        "paper": True,
    }
    return GuardState(**{**base, **over})


@pytest.fixture(scope="session")
def make_ticket() -> Callable[..., BracketOrder]:
    return ticket


@pytest.fixture(scope="session")
def make_state() -> Callable[..., GuardState]:
    return state


@pytest.fixture(scope="session")
def make_account() -> Callable[..., AccountInfo]:
    return account
