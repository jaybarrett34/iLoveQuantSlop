"""numbers_check on a hand-built window where every value is known.

Bars (from ``hand_bars``): closes 20000, 20010, 20020, 20030, opens are the
previous close, highs = max(o, c) + 1, lows = min(o, c) - 1. So the window
spans 19999 to 20031, last close 20030, net change +30.
"""

from __future__ import annotations

import pytest
from llm_helpers import hand_bars, make_window

from ilqs.core.models import Window
from ilqs.llm.checks import extract_numbers, numbers_check

FEATURES = {"ema20": 20012.25, "rsi14": 61.3, "atr14": 4.5, "ret_15": 0.0015}


@pytest.fixture
def window() -> Window:
    return make_window(hand_bars([20000.0, 20010.0, 20020.0, 20030.0]), FEATURES)


def test_grounded_rationale_has_no_unmatched_numbers(window: Window) -> None:
    text = (
        "Close 20,030 sits 17.75 points above the EMA at 20012.25 with RSI 61.3; "
        "price is up 30 points off the 19999 low and ATR is 4.5."
    )
    assert numbers_check(text, window) == []


def test_invented_price_is_flagged(window: Window) -> None:
    assert numbers_check("Resistance at 20150.75 caps it.", window) == [20150.75]


def test_price_within_one_tick_matches_but_two_ticks_off_is_flagged(window: Window) -> None:
    assert numbers_check("VWAP-like level 20012.5", window) == []  # ema20 + 1 tick
    assert numbers_check("level 20012.75", window) == [20012.75]  # ema20 + 2 ticks


def test_rsi_within_half_point_matches(window: Window) -> None:
    assert numbers_check("RSI near 61.7", window) == []
    assert numbers_check("RSI near 62.5", window) == [62.5]


def test_percent_numbers_match_percent_values_only(window: Window) -> None:
    # ret_15 = 0.0015 -> 0.15%; net change 30 / 20000 = 0.15% as well.
    assert numbers_check("up 0.15% today", window) == []
    assert numbers_check("up 2.4% today", window) == [2.4]
    assert numbers_check("up 4.5% today", window) == [4.5]  # 4.5 is ATR in points, not a percent


def test_counts_periods_times_and_dates_are_not_checked(window: Window) -> None:
    text = (
        "Over the last 15 minutes and 3 bars the 20 EMA and ema20 held; "
        "at 09:45 on 2025-03-14 (t-5) confidence 0.7."
    )
    assert extract_numbers(text) == []


def test_comma_thousands_and_signs_are_parsed(window: Window) -> None:
    values = [m.value for m in extract_numbers("from 20,010.00 to -3.25 then +7")]
    assert values == [20010.0, -3.25, 7.0]


def test_numbers_are_reported_in_order_of_appearance(window: Window) -> None:
    assert numbers_check("targets 21000 then 19000.5 then 20030", window) == [21000.0, 19000.5]
