"""Export of reviews to the Labels tab queue: anonymized, shifted, readable by the store."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from ilqs.agents.labeling import ReviewedTrade, export_reviews_for_labeling
from ilqs.core.models import ReviewScores, Trade, TradeReview
from ilqs.core.settings import Settings
from ilqs.labels.store import CsvLabelStore

SHIFT = timedelta(weeks=-100)


def _item(trade: Trade, lesson: str = "Skip it.") -> ReviewedTrade:
    review = TradeReview(
        trade_id=trade.client_id,
        setup=f"Long from acct123 on {trade.entry_ts.date().isoformat()} at the EMA20.",
        execution=f"Trade {trade.client_id} entered at the limit.",
        mistakes="None.",
        rule_violations=[],
        lesson=lesson,
        self_scores=ReviewScores(
            setup_read=5, execution=5, rule_adherence=5, lesson_quality=5, overall=5
        ),
    )
    return ReviewedTrade(trade=trade, review=review, produced_by="fake/fake-1")


def _queue(settings: Settings) -> Path:
    return settings.labels_dir / CsvLabelStore.QUEUE_FILE


def test_rows_are_anonymized(make_trade: Callable[..., Trade], settings: Settings) -> None:
    trade = make_trade(client_id="acct123-ord9")
    export_reviews_for_labeling(
        [_item(trade)], _queue(settings), shift=SHIFT, account_ids=["acct123"]
    )
    raw = _queue(settings).read_text()
    assert "acct123" not in raw
    assert trade.entry_ts.date().isoformat() not in raw
    shifted_day = (trade.entry_ts + SHIFT).date().isoformat()
    assert shifted_day in raw  # the date in the review text moved by the same offset


def test_timestamps_shift_by_the_fixed_offset(
    make_trade: Callable[..., Trade], settings: Settings
) -> None:
    trade = make_trade()
    export_reviews_for_labeling([_item(trade)], _queue(settings), shift=SHIFT)
    store = CsvLabelStore(settings.labels_dir, settings.results_dir, settings.labels_dir)
    (row,) = store.queue()
    assert datetime.fromisoformat(row.trade["entry_ts"]) - trade.entry_ts == SHIFT
    assert datetime.fromisoformat(row.trade["exit_ts"]) - trade.exit_ts == SHIFT
    assert row.trade["entry_ct"] == "09:30"  # bar 60 of the 08:30 CT session
    assert row.review.self_scores is None
    assert row.review.trade_id == row.trade["trade_id"] != trade.client_id


def test_export_keeps_existing_rows_and_replaces_same_review(
    make_trade: Callable[..., Trade], settings: Settings
) -> None:
    a, b = make_trade(client_id="a"), make_trade(client_id="b", entry_index=90)
    path = _queue(settings)
    export_reviews_for_labeling([_item(a, "old")], path)
    n = export_reviews_for_labeling([_item(a, "new"), _item(b)], path)
    lessons = [
        r.review.lesson
        for r in CsvLabelStore(
            settings.labels_dir, settings.results_dir, settings.labels_dir
        ).queue()
    ]
    assert n == 2
    assert sorted(lessons) == ["Skip it.", "new"]
    assert b"\r\n" not in path.read_bytes()
