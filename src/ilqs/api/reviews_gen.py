"""Fill the Labels queue: replay a strategy, review its trades, queue them for a human score.

Two ways to write the reviews:

- ``stub``: a fixed template built from the trade facts. Instant and free; it exists so the
  rating flow can be tried end to end. Rows are marked ``produced_by="stub/template"`` so
  they never count as model output in any evaluation.
- a model (``claude``, ``gemini``, ...): the real ``TradeReviewer`` agent, one call per trade.

Either way the rows go through ``export_reviews_for_labeling`` (anonymized, self-scores
dropped), the same path the evaluation pipeline uses.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from typing import TYPE_CHECKING

from ilqs.agents.labeling import ReviewedTrade, export_reviews_for_labeling
from ilqs.agents.reviewer import TradeReviewer
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import Trade, TradeReview

if TYPE_CHECKING:
    from ilqs.api.context import AppContext

FIRST_DAY = date(2024, 1, 2)
LAST_DAY = date(2025, 12, 19)
MAX_DAYS_TRIED = 20


def _weekdays(seed: int) -> list[date]:
    rng = random.Random(seed)
    span = (LAST_DAY - FIRST_DAY).days
    out: list[date] = []
    while len(out) < MAX_DAYS_TRIED:
        d = FIRST_DAY + timedelta(days=rng.randrange(span))
        if d.weekday() < 5 and d not in out:
            out.append(d)
    return out


def closed_trades(c: AppContext, strategy: str, count: int, seed: int) -> list[Trade]:
    """Replay ``strategy`` on random past sessions until ``count`` trades closed."""
    spec = c.services.strategies.get(strategy)
    runner = c.services.runner
    trades: list[Trade] = []
    for i, day in enumerate(_weekdays(seed)):
        events = runner.stream(spec, "prior_data", seed + i, run_id=f"gen-{seed}-{i}", date=day)
        for e in events:
            if e.kind == "trade_closed":
                trades.append(Trade.model_validate(e.payload))
        if len(trades) >= count:
            break
    return trades[:count]


def stub_review(t: Trade, strategy: str) -> TradeReview:
    """A plain template review. Not model output; marked as a stub in the queue."""
    side = "long" if t.side.value == "buy" else "short"
    won = t.pnl_usd > 0
    return TradeReview(
        trade_id=t.client_id,
        setup=f"{strategy} {side} entry at {t.entry_price:.2f} on its own signal.",
        execution=f"Limit filled; closed by {t.exit_reason.value.replace('_', ' ')} "
        f"at {t.exit_price:.2f}.",
        mistakes="None obvious." if won else "Entry against the short-term move; the stop was hit.",
        rule_violations=[],
        lesson="Keep size fixed and let the bracket work." if won else "Wait for confirmation.",
    )


def generate(
    c: AppContext, count: int, strategy: str, model: str | None, stub: bool, seed: int
) -> tuple[int, str]:
    """Queue up to ``count`` reviews. Returns (rows written, produced_by)."""
    trades = closed_trades(c, strategy, count, seed)
    if not trades:
        raise IlqsError(ErrorCode.E_DATA_MISSING, f"{strategy} closed no trades on the days tried")
    items: list[ReviewedTrade] = []
    if stub:
        produced = "stub/template"
        items = [
            ReviewedTrade(trade=t, review=stub_review(t, strategy), produced_by=produced)
            for t in trades
        ]
    else:
        provider = c.models.provider(model)
        reviewer = TradeReviewer(provider, c.services.bars)
        produced = f"{provider.name}/{getattr(provider, 'model', '')}".rstrip("/")
        # One provider call per trade; a failed review is skipped, not retried here.
        for t in trades:
            run = reviewer.review(t)
            if run.status == "ok" and run.review is not None:
                items.append(ReviewedTrade(trade=t, review=run.review, produced_by=run.produced_by))
        if not items:
            raise IlqsError(ErrorCode.E_PROVIDER_ERROR, "the model produced no valid reviews")
    path = c.services.settings.labels_dir / "reviews_to_score.jsonl"
    return export_reviews_for_labeling(items, path), produced
