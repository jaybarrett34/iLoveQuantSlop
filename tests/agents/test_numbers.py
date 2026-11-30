"""Grounding check for assistant replies: which numbers count as supported."""

from __future__ import annotations

from ilqs.agents.numbers import extract_claims, unsupported_numbers


def test_rounded_value_matches_at_the_precision_shown() -> None:
    assert unsupported_numbers("win rate 0.53", [{"win_rate": 0.5312}]) == []
    assert unsupported_numbers("win rate 0.54", [{"win_rate": 0.5312}]) == ["0.54"]


def test_percent_matches_a_fraction() -> None:
    assert unsupported_numbers("won 53% of trades", [{"win_rate": 0.5312}]) == []


def test_loss_is_matched_in_absolute_value() -> None:
    assert unsupported_numbers("it lost $120", [{"net_usd": -120.0}]) == []


def test_dates_must_appear_verbatim() -> None:
    assert unsupported_numbers("on 2025-03-14", ["replayed 2025-03-14"]) == []
    assert unsupported_numbers("on 2025-03-15", ["replayed 2025-03-14"]) == ["2025-03-15"]


def test_indicator_periods_and_list_markers_are_not_claims() -> None:
    text = "1. Price held the 20 EMA on the 5-minute chart at 20101.25"
    assert extract_claims(text) == ["20101.25"]
