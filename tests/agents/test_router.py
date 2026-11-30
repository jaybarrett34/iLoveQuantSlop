"""Backtest mode routing: explicit words, then context, then the LLM tie-break."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from ilqs.agents.router import decide_backtest_route, is_backtest_request, route_backtest


@pytest.mark.parametrize(
    "text",
    [
        "Run trend_pullback through Monte Carlo",
        "simulate 200 sessions of orb",
        "try vwap_trend on random synthetic days",
    ],
)
def test_monte_carlo_words_pick_monte_carlo(text: str) -> None:
    decision = decide_backtest_route(text)
    assert (decision.mode, decision.rule) == ("monte_carlo", "explicit")


@pytest.mark.parametrize(
    "text",
    [
        "Replay vwap_trend",
        "Backtest orb on 2025-03-14",
        "How would prior_day have done on March 14?",
        "test noise_band on historical data from last week",
    ],
)
def test_history_words_or_a_date_pick_prior_data(text: str) -> None:
    decision = decide_backtest_route(text)
    assert (decision.mode, decision.rule) == ("prior_data", "explicit")


def test_date_in_context_picks_prior_data() -> None:
    decision = decide_backtest_route("Backtest trend_pullback", {"date": "2025-03-14"})
    assert (decision.mode, decision.rule) == ("prior_data", "context")


def test_robustness_question_picks_monte_carlo() -> None:
    decision = decide_backtest_route("Is noise_band robust, or was the result luck?")
    assert (decision.mode, decision.rule) == ("monte_carlo", "context")


def test_ambiguous_request_without_llm_defaults_to_prior_data() -> None:
    decision = decide_backtest_route("Backtest trend_pullback")
    assert (decision.mode, decision.rule) == ("prior_data", "default")


def test_conflicting_explicit_words_are_not_decided_by_rules() -> None:
    decision = decide_backtest_route("replay it, then simulate it")
    assert decision.rule == "default"


def test_llm_breaks_ties(scripted: Callable[..., Any]) -> None:
    llm = scripted(['{"mode": "monte_carlo"}'])
    decision = decide_backtest_route("Backtest trend_pullback", provider=llm)
    assert (decision.mode, decision.rule) == ("monte_carlo", "llm")
    assert len(llm.calls) == 1


def test_llm_is_not_asked_when_a_rule_decides(scripted: Callable[..., Any]) -> None:
    llm = scripted(['{"mode": "prior_data"}'])
    assert route_backtest("monte carlo on orb", provider=llm) == "monte_carlo"
    assert llm.calls == []


def test_unusable_llm_answer_falls_back_to_default(scripted: Callable[..., Any]) -> None:
    decision = decide_backtest_route("Backtest trend_pullback", provider=scripted(["dunno"]))
    assert (decision.mode, decision.rule) == ("prior_data", "default")


def test_backtest_intent_ignores_plain_market_questions() -> None:
    assert is_backtest_request("Run the orb strategy please")
    assert is_backtest_request("monte carlo trend_pullback")
    assert not is_backtest_request("What did price do yesterday?")
    assert not is_backtest_request("Buy 1 at 20000 with a 10 point stop")
