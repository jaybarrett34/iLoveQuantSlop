"""Anonymize real trades before a model or a human rater sees them.

STYLE.md: real trades are anonymized (account ids dropped, timestamps shifted)
before any LLM sees them. ``Anonymizer`` does that one job for the trade
reviewer and for the label export:

- the trade's ``client_id`` (which may embed broker ids) becomes a stable
  hashed id (``t`` + 8 hex digits);
- timestamps move by one fixed offset, a whole number of weeks by default, so
  weekday and clock time survive but the real date does not;
- the Central Time clock (``09:41``) is kept, since the desk rules need it;
- free text is scrubbed: the client id and any listed secrets (account ids)
  are replaced, and ISO dates are shifted by the same offset.

Report:
    Privacy step for real trades (M6 data governance). Feeds the trade facts
    in ``labels/reviews_to_score.jsonl`` and the trade-review prompts.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any

from ilqs.core.models import Trade, TradeReview
from ilqs.core.seeds import stable_seed
from ilqs.core.timeutil import to_ct, utc

DEFAULT_SHIFT = timedelta(weeks=-520)
REDACTED = "[redacted]"
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_TEXT_FIELDS = ("setup", "execution", "mistakes", "lesson")


class Anonymizer:
    """Stable ids, shifted times and scrubbed text for one export or review batch.

    Args:
        shift: Added to every timestamp and ISO date.
        salt: Mixed into the hashed ids, so ids differ between projects.
        secrets: Strings to redact from free text (account ids, account names).
    """

    def __init__(
        self, shift: timedelta = DEFAULT_SHIFT, salt: str = "ilqs", secrets: Iterable[str] = ()
    ) -> None:
        self.shift = shift
        self.salt = salt
        self.secrets = tuple(s for s in secrets if s)

    def _hash(self, kind: str, value: str) -> str:
        return f"{stable_seed(self.salt, kind, value) & 0xFFFFFFFF:08x}"

    def trade_id(self, client_id: str) -> str:
        """``t`` + 8 hex digits, stable for the same client id and salt."""
        return "t" + self._hash("trade", client_id)

    def review_id(self, client_id: str) -> str:
        """``r`` + 8 hex digits; matches the label id pattern."""
        return "r" + self._hash("review", client_id)

    def ts(self, when: datetime) -> str:
        """Shifted UTC timestamp, ISO 8601."""
        return (utc(when) + self.shift).isoformat()

    @staticmethod
    def clock_ct(when: datetime) -> str:
        """Central Time clock, ``HH:MM``. Carries no date."""
        return to_ct(when).strftime("%H:%M")

    def _shift_date(self, m: re.Match[str]) -> str:
        try:
            d = date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return m[0]
        return (d + timedelta(days=self.shift.days)).isoformat()

    def scrub(self, text: str, client_id: str | None = None) -> str:
        """Replace the client id and secrets, and shift ISO dates, in ``text``."""
        if client_id:
            text = text.replace(client_id, self.trade_id(client_id))
        for s in self.secrets:
            text = text.replace(s, REDACTED)
        return _ISO_DATE.sub(self._shift_date, text)

    def facts(self, trade: Trade) -> dict[str, Any]:
        """The trade facts a rater or a model may see."""
        return {
            "trade_id": self.trade_id(trade.client_id),
            "side": str(trade.side),
            "qty": trade.qty,
            "entry_price": trade.entry_price,
            "entry_ts": self.ts(trade.entry_ts),
            "entry_ct": self.clock_ct(trade.entry_ts),
            "exit_price": trade.exit_price,
            "exit_ts": self.ts(trade.exit_ts),
            "exit_ct": self.clock_ct(trade.exit_ts),
            "exit_reason": str(trade.exit_reason),
            "pnl_ticks": trade.pnl_ticks,
            "pnl_usd": trade.pnl_usd,
        }

    def review(self, review: TradeReview, trade: Trade) -> TradeReview:
        """``review`` with the anonymized trade id and scrubbed text."""
        cid = trade.client_id
        update: dict[str, Any] = {k: self.scrub(getattr(review, k), cid) for k in _TEXT_FIELDS}
        update["rule_violations"] = [self.scrub(v, cid) for v in review.rule_violations]
        update["trade_id"] = self.trade_id(cid)
        return review.model_copy(update=update)
