"""Risk critic: it may shrink or kill a ticket, never widen it."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from ilqs.agents.critic import (
    CriticProposal,
    RiskCritic,
    apply_conservative,
    level_proposal,
    reward_ticks,
    risk_ticks,
)
from ilqs.core.models import MNQ, BracketOrder, OrderType, Side

TICK = MNQ.tick_size


def _ticket(
    side: Side = Side.BUY,
    qty: int = 2,
    price: float = 20000.0,
    stop_ticks: int = 40,
    target_ticks: int = 80,
) -> BracketOrder:
    s = side.sign
    return BracketOrder(
        client_id="ai-1",
        side=side,
        qty=qty,
        type=OrderType.LIMIT,
        price=price,
        stop_loss=price - s * stop_ticks * TICK,
        take_profit=price + s * target_ticks * TICK,
    )


tickets = st.builds(
    _ticket,
    side=st.sampled_from(list(Side)),
    qty=st.integers(1, 10),
    price=st.integers(60000, 100000).map(lambda n: n * TICK),
    stop_ticks=st.integers(1, 400),
    target_ticks=st.integers(1, 800),
)
# Realistic MNQ prices; non-finite and absurd values have their own test below.
prices = st.one_of(st.none(), st.floats(1000, 100000))
proposals = st.builds(
    CriticProposal,
    action=st.sampled_from(["approve", "reduce", "veto"]),
    qty=st.one_of(st.none(), st.integers(-3, 60)),
    stop_loss=prices,
    take_profit=prices,
)


@settings(max_examples=400, deadline=None)
@given(ticket=tickets, proposal=proposals, cap=st.one_of(st.none(), st.integers(-1, 12)))
def test_critic_never_widens_risk(
    ticket: BracketOrder, proposal: CriticProposal, cap: int | None
) -> None:
    verdict = apply_conservative(ticket, proposal, max_qty=cap)
    if verdict.vetoed:
        assert verdict.ticket is None
        return
    new = verdict.ticket
    assert new is not None
    assert 1 <= new.qty <= ticket.qty
    assert risk_ticks(new) <= risk_ticks(ticket) + 1e-9
    assert reward_ticks(new) <= reward_ticks(ticket) + 1e-9
    assert (new.side, new.price, new.type, new.client_id) == (
        ticket.side,
        ticket.price,
        ticket.type,
        ticket.client_id,
    )
    assert risk_ticks(new) >= 1 - 1e-9
    assert reward_ticks(new) >= 1 - 1e-9


def test_reduce_applies_a_smaller_qty_and_a_tighter_stop() -> None:
    verdict = apply_conservative(
        _ticket(qty=3), CriticProposal(action="reduce", qty=1, stop_loss=19995.0)
    )
    assert verdict.ticket is not None
    assert (verdict.ticket.qty, verdict.ticket.stop_loss) == (1, 19995.0)


def test_wider_stop_and_bigger_qty_are_ignored() -> None:
    verdict = apply_conservative(_ticket(qty=1), CriticProposal(qty=5, stop_loss=19900.0))
    assert verdict.ticket is not None
    assert (verdict.ticket.qty, verdict.ticket.stop_loss) == (1, 19990.0)
    assert len(verdict.ignored) == 2


def test_zero_qty_is_a_veto() -> None:
    assert apply_conservative(_ticket(), CriticProposal(qty=0)).vetoed


def test_target_is_pulled_inside_a_level_in_the_way() -> None:
    ticket = _ticket(side=Side.SELL, price=20000.0, target_ticks=80)  # target 19980
    proposal = level_proposal(ticket, [19990.0, 19985.0, 20010.0, 19970.0])
    verdict = apply_conservative(ticket, proposal)
    assert verdict.ticket is not None
    assert verdict.ticket.take_profit == 19990.0 + TICK


def test_level_beyond_the_target_changes_nothing() -> None:
    ticket = _ticket(price=20000.0, target_ticks=80)  # target 20020
    assert level_proposal(ticket, [20030.0, 19990.0]).take_profit is None


def test_desk_rules_veto_a_wide_stop_before_asking_the_llm(
    scripted: Callable[..., Any],
) -> None:
    llm = scripted(['{"action": "approve"}'])
    verdict = RiskCritic(provider=llm, max_risk_ticks=20).review(_ticket(stop_ticks=40))
    assert verdict.vetoed
    assert llm.calls == []


def test_unparseable_llm_reply_still_applies_caps(scripted: Callable[..., Any]) -> None:
    critic = RiskCritic(provider=scripted(['{"action": "widen"}']), max_qty=1)
    verdict = critic.review(_ticket(qty=3), {"levels": [20005.0]})
    assert verdict.ticket is not None
    assert (verdict.ticket.qty, verdict.ticket.take_profit) == (1, 20005.0 - TICK)


def test_llm_veto_removes_the_ticket(scripted: Callable[..., Any]) -> None:
    critic = RiskCritic(provider=scripted(['{"action": "veto", "reason": "into news"}']))
    verdict = critic.review(_ticket())
    assert verdict.vetoed
    assert verdict.reason == "into news"


def test_non_prices_are_ignored() -> None:
    for junk in (float("nan"), float("inf"), 4.5e307):
        verdict = apply_conservative(_ticket(), CriticProposal(stop_loss=junk, take_profit=junk))
        assert verdict.ticket == _ticket()
        assert len(verdict.ignored) == 2
