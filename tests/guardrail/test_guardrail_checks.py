"""Deterministic pre-trade checks (src/ilqs/guardrail/checks.py)."""

from __future__ import annotations

from datetime import UTC, datetime

from hypothesis import given
from hypothesis import settings as hsettings
from hypothesis import strategies as st

from ilqs.core.models import AccountKind, Side
from ilqs.core.settings import Settings
from ilqs.guardrail.checks import Guardrail, MinutesToFlatCheck, risk_usd

GUARD = Guardrail.from_settings(Settings(max_position=2, daily_loss_limit_usd=2000.0))


def failed(verdict) -> set[str]:
    return {c.name for c in verdict.checks if not c.passed}


def test_baseline_ticket_passes_every_check(make_ticket, make_state):
    verdict = GUARD.check(make_ticket(), make_state())
    assert verdict.passed, failed(verdict)
    assert len(verdict.checks) == 7


def test_position_after_fill_above_max_is_blocked(make_ticket, make_state):
    verdict = GUARD.check(make_ticket(qty=1), make_state(position_qty=2))
    assert failed(verdict) == {"max_position"}


def test_reducing_ticket_is_allowed_at_max_position(make_ticket, make_state):
    sell = make_ticket(side=Side.SELL, price=20_001.0, stop_loss=20_011.0, take_profit=19_981.0)
    assert GUARD.check(sell, make_state(position_qty=2)).passed


def test_stop_out_larger_than_loss_room_is_blocked(make_ticket, make_state):
    # risk = 10 pts * $2 + 2.77 ticks * $0.50 = $21.385; room = 2000 - 1980 = $20
    verdict = GUARD.check(make_ticket(), make_state(day_pnl_usd=-1980.0))
    assert failed(verdict) == {"daily_loss_room"}


def test_profit_today_does_not_enlarge_loss_room(make_ticket, make_state):
    big = make_ticket(qty=10, stop_loss=19_899.0, take_profit=20_199.0)  # 100 pt stop, about $2014
    assert "daily_loss_room" in failed(GUARD.check(big, make_state(day_pnl_usd=5000.0)))


def test_risk_usd_is_stop_distance_plus_cost(make_ticket):
    # hand-worked: 10 points * $2/point + 2.77 ticks * $0.50 = $21.385 per contract
    assert abs(risk_usd(make_ticket(qty=2)) - 2 * 21.385) < 1e-9


def test_limit_more_than_half_atr_from_last_is_blocked(make_ticket, make_state):
    far = make_ticket(price=19_995.0, stop_loss=19_985.0, take_profit=20_015.0)  # 5 pts > 4
    assert failed(GUARD.check(far, make_state())) == {"limit_near_last"}


def test_missing_atr_blocks_the_ticket(make_ticket, make_state):
    assert "limit_near_last" in failed(GUARD.check(make_ticket(), make_state(atr=None)))


def test_off_tick_price_is_blocked(make_ticket, make_state):
    odd = make_ticket(price=19_999.1, stop_loss=19_989.0, take_profit=20_019.0)
    assert "bracket_sanity" in failed(GUARD.check(odd, make_state()))


def test_stop_tighter_than_four_ticks_is_blocked(make_ticket, make_state):
    tight = make_ticket(stop_loss=19_998.5)  # 0.5 pt = 2 ticks
    assert "bracket_sanity" in failed(GUARD.check(tight, make_state()))


def test_account_that_cannot_trade_is_blocked(make_ticket, make_state, make_account):
    verdict = GUARD.check(make_ticket(), make_state(account=make_account(can_trade=False)))
    assert failed(verdict) == {"account_kind"}


def test_missing_account_is_blocked(make_ticket, make_state):
    assert "account_kind" in failed(GUARD.check(make_ticket(), make_state(account=None)))


def test_live_venue_with_switch_on_passes(make_ticket, make_state):
    assert GUARD.check(make_ticket(), make_state(paper=False, allow_execution=True)).passed


def test_guard_state_defaults_to_a_live_venue(make_state):
    from ilqs.guardrail.checks import GuardState

    assert GuardState(now=datetime(2025, 3, 14, 15, 0, tzinfo=UTC)).paper is False


# ── flat time ────────────────────────────────────────────────────────────────


def test_minutes_to_flat_counts_to_1508_ct():
    check = MinutesToFlatCheck("15:08")
    # 15:00 CT on a Friday (20:00 UTC in March, CDT) is 8 minutes before the flat
    assert check.minutes_to_flat(datetime(2025, 3, 14, 20, 0, tzinfo=UTC)) == 8.0


def test_inside_flat_window_is_blocked(make_ticket, make_state):
    late = make_state(now=datetime(2025, 3, 14, 20, 5, tzinfo=UTC))  # 15:05 CT, 3 min left
    assert failed(GUARD.check(make_ticket(), late)) == {"minutes_to_flat"}


def test_weekend_is_closed():
    check = MinutesToFlatCheck("15:08")
    assert check.minutes_to_flat(datetime(2025, 3, 15, 16, 0, tzinfo=UTC)) is None


def test_sunday_evening_counts_to_monday_flat():
    check = MinutesToFlatCheck("15:08")
    # Sunday 18:00 CT -> Monday 15:08 CT is 21h08m
    mins = check.minutes_to_flat(datetime(2025, 3, 16, 23, 0, tzinfo=UTC))
    assert mins == 21 * 60 + 8


# ── properties ───────────────────────────────────────────────────────────────

ANY_STATE = {
    "position_qty": st.integers(-2, 2),
    "day_pnl_usd": st.floats(-1500, 5000, allow_nan=False),
    "allow_execution": st.booleans(),
    "paper": st.booleans(),
    "atr": st.one_of(st.none(), st.floats(0.5, 40)),
    "minute": st.integers(0, 7 * 24 * 60 - 1),
}


@hsettings(max_examples=150, deadline=None)
@given(
    side=st.sampled_from(Side),
    qty=st.integers(1, 3),
    stop_ticks=st.integers(1, 300),
    can_trade=st.booleans(),
    **ANY_STATE,
)
def test_live_funded_is_always_refused(
    make_ticket, make_state, make_account, side, qty, stop_ticks, can_trade, minute, **fields
):
    """Whatever else is true, a live funded account never passes."""
    price = 20_000.0
    stop = price - side.sign * stop_ticks * 0.25
    target = price + side.sign * 2 * stop_ticks * 0.25
    t = make_ticket(side=side, qty=qty, price=price, stop_loss=stop, take_profit=target)
    now = datetime(2025, 3, 10, 5, 0, tzinfo=UTC).timestamp() + minute * 60
    s = make_state(
        account=make_account(AccountKind.LIVE_FUNDED, can_trade),
        last_price=price,
        now=datetime.fromtimestamp(now, UTC),
        **fields,
    )
    verdict = GUARD.check(t, s)
    assert not verdict.passed
    assert "account_kind" in failed(verdict)


@hsettings(max_examples=150, deadline=None)
@given(
    kind=st.sampled_from([AccountKind.PRACTICE, AccountKind.COMBINE, AccountKind.XFA]),
    **{k: v for k, v in ANY_STATE.items() if k not in ("allow_execution", "paper")},
)
def test_execution_switch_off_always_blocks_a_live_venue(
    make_ticket, make_state, make_account, kind, minute, **fields
):
    """With the switch off, nothing reaches a real broker, however good the ticket."""
    now = datetime.fromtimestamp(
        datetime(2025, 3, 10, 5, tzinfo=UTC).timestamp() + minute * 60, UTC
    )
    s = make_state(
        account=make_account(kind), paper=False, allow_execution=False, now=now, **fields
    )
    verdict = GUARD.check(make_ticket(), s)
    assert not verdict.passed
    assert "execution_switch" in failed(verdict)
