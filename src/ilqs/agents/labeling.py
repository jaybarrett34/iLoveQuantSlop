"""Export trade reviews to the human Labels tab queue (``labels/reviews_to_score.jsonl``).

Each row is a ``ilqs.labels.schema.ReviewToScore``: an anonymized review id, the
review with its trade id hashed and its text scrubbed, and the trade facts with
timestamps shifted by one fixed offset and no account ids. The agent's own
``self_scores`` are dropped so they cannot anchor the human.

Existing rows are kept; a row with the same ``review_id`` is replaced. The file
is written atomically with LF endings, one JSON object per line.

Report:
    Builds the human evaluation set for judge vs human agreement (agents
    evaluation). Writes ``labels/reviews_to_score.jsonl``.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterable
from datetime import timedelta
from pathlib import Path

from ilqs.agents.anonymize import DEFAULT_SHIFT, Anonymizer
from ilqs.core.models import Frozen, Trade, TradeReview
from ilqs.labels.schema import ReviewToScore


class ReviewedTrade(Frozen):
    """A closed trade with the review the agent wrote for it."""

    trade: Trade
    review: TradeReview
    produced_by: str = ""


def to_label_row(item: ReviewedTrade, anon: Anonymizer) -> ReviewToScore:
    """One anonymized queue row."""
    review = anon.review(item.review, item.trade).model_copy(update={"self_scores": None})
    return ReviewToScore(
        review_id=anon.review_id(item.trade.client_id),
        review=review,
        trade=anon.facts(item.trade),
        produced_by=item.produced_by,
    )


def _read(path: Path) -> list[ReviewToScore]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [ReviewToScore.model_validate_json(x) for x in lines if x.strip()]


def export_reviews_for_labeling(
    trades: Iterable[ReviewedTrade],
    path: Path,
    shift: timedelta = DEFAULT_SHIFT,
    account_ids: Iterable[str] = (),
) -> int:
    """Write anonymized review rows for the human rater.

    Args:
        trades: Reviewed trades to queue.
        path: Usually ``settings.labels_dir / "reviews_to_score.jsonl"``.
        shift: Fixed offset added to every timestamp and ISO date.
        account_ids: Account ids or names to redact from review text.

    Returns:
        Number of rows written for ``trades`` (after de-duplication).
    """
    anon = Anonymizer(shift=shift, secrets=account_ids)
    new = {r.review_id: r for r in (to_label_row(t, anon) for t in trades)}
    rows = [r for r in _read(path) if r.review_id not in new] + list(new.values())
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".queue-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(r.model_dump_json() + "\n" for r in rows)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return len(new)
