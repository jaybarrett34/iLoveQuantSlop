"""Trade reviewer: bars without hindsight in the setup, anonymized prompt, lesson memory."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from ilqs.agents.memory import LessonMemory, features_for, pre_trend
from ilqs.agents.reviewer import TradeReviewer, split_bars
from ilqs.core.errors import ErrorCode
from ilqs.core.models import Bar, FillReason, Side, Trade
from ilqs.core.settings import Settings

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class _Bars:
    def __init__(self, bars: list[Bar]) -> None:
        self._bars = bars

    def bars(self, start: Any, end: Any) -> list[Bar]:
        return [b for b in self._bars if start <= b.ts < end]


def _reviewer(provider: Any, bars: list[Bar], settings: Settings) -> TradeReviewer:
    return TradeReviewer(provider, _Bars(bars), LessonMemory.from_settings(settings))


def test_setup_bars_all_closed_before_the_entry(
    make_trade: Callable[..., Trade], session_bars: list[Bar]
) -> None:
    trade = make_trade(entry_index=60)
    before, after = split_bars(session_bars, trade)
    assert before
    assert all(b.ts + timedelta(minutes=1) <= trade.entry_ts for b in before)
    assert after[0].ts == session_bars[60].ts  # the entry bar is shown as "after"


def test_review_uses_the_trades_own_id_and_stores_the_lesson(
    scripted: Callable[..., Any],
    review_json: Callable[..., str],
    make_trade: Callable[..., Trade],
    session_bars: list[Bar],
    settings: Settings,
) -> None:
    trade = make_trade()
    run = _reviewer(scripted([review_json()]), session_bars, settings).review(trade)
    assert run.status == "ok"
    assert run.review is not None
    assert run.review.trade_id == trade.client_id
    stored = LessonMemory.from_settings(settings).all()
    assert [(s.trade_id, s.lesson) for s in stored] == [(trade.client_id, run.review.lesson)]


def test_prompt_has_no_dates_and_no_raw_trade_id(
    scripted: Callable[..., Any],
    review_json: Callable[..., str],
    make_trade: Callable[..., Trade],
    session_bars: list[Bar],
    settings: Settings,
) -> None:
    llm = scripted([review_json()])
    _reviewer(llm, session_bars, settings).review(make_trade(client_id="acct555-ord1"))
    prompt = llm.calls[0].prompt
    assert ISO_DATE.search(prompt) is None
    assert "acct555" not in prompt
    # Clock times stay, in Central Time: bar 60 opens 14:30 UTC on 2025-03-14, 09:30 CDT.
    assert '"entry_ct": "09:30"' in prompt


def test_similar_earlier_lesson_is_shown_and_dissimilar_is_not(
    scripted: Callable[..., Any],
    review_json: Callable[..., str],
    make_trade: Callable[..., Trade],
    session_bars: list[Bar],
    settings: Settings,
) -> None:
    first = make_trade(client_id="a", entry_index=40)
    other = make_trade(
        client_id="b", entry_index=380 - 12, side=Side.SELL, reason=FillReason.STOP_LOSS
    )
    later = make_trade(client_id="c", entry_index=45)
    llm = scripted(
        [
            review_json(lesson="LESSON-A"),
            review_json(lesson="LESSON-B"),
            review_json(lesson="LESSON-C"),
        ]
    )
    reviewer = _reviewer(llm, session_bars, settings)
    reviewer.review(first)
    reviewer.review(other)
    run = reviewer.review(later)
    assert "LESSON-A" in llm.calls[2].prompt
    assert "LESSON-B" not in llm.calls[2].prompt
    assert run.lessons_used == ["a"]


def test_invalid_json_is_retried_once_then_recorded(
    scripted: Callable[..., Any],
    review_json: Callable[..., str],
    make_trade: Callable[..., Trade],
    session_bars: list[Bar],
    settings: Settings,
) -> None:
    ok = _reviewer(scripted(["not json", review_json()]), session_bars, settings)
    assert ok.review(make_trade()).attempts == 2
    bad = _reviewer(scripted(["nope", "still nope"]), session_bars, settings)
    run = bad.review(make_trade(client_id="z"))
    assert (run.status, run.attempts, run.review) == ("parse_error", 2, None)
    assert run.error_code == str(ErrorCode.E_PARSE_SCHEMA)
    assert [s.trade_id for s in LessonMemory.from_settings(settings).all()] == ["acct123-ord9"]


def test_pre_trend_reads_direction_from_bars_before(bars_factory: Callable[..., list[Bar]]) -> None:
    assert pre_trend(bars_factory(seed_name="up", n=30, drift=2.0, sd=0.5)) == "up"
    assert pre_trend(bars_factory(seed_name="down", n=30, drift=-2.0, sd=0.5)) == "down"


def test_features_bucket_entry_time(make_trade: Callable[..., Trade]) -> None:
    assert features_for(make_trade(entry_index=10), []).time_bucket == "open"
    assert features_for(make_trade(entry_index=370, hold=5), []).time_bucket == "close"
