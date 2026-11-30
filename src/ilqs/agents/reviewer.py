"""Trade reviewer: a ``TradeReview`` for one closed trade, from the bars around it.

The reviewer fetches 1-minute bars before the entry (only bars that closed by
the entry, so the setup is read without hindsight) and from the entry to a
little after the exit, shows them with the anonymized trade facts, the desk
rules and the lessons of similar earlier trades, and asks the model for a
``TradeReview``. One retry on invalid JSON; after that the run is recorded as
``parse_error``. A successful review's lesson goes into ``LessonMemory``.

The model never sees a date or an account id: times are Central Time clock
times and the trade id is hashed (``Anonymizer``).

Report:
    The trade-review agent (M5 agent with memory, M6 privacy). Its reviews are
    scored by the LLM judge and by a human on the same rubric; the agreement
    is reported in the agents evaluation.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, Field

from ilqs.agents.anonymize import Anonymizer
from ilqs.agents.memory import LessonMemory, features_for
from ilqs.agents.prompts import DESK_RULES, RETRY_SUFFIX, REVIEWER_PROMPT, REVIEWER_SYSTEM
from ilqs.core.errors import ErrorCode
from ilqs.core.interfaces import BarSource
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import Bar, LLMRequest, LLMResult, LLMStatus, Trade, TradeReview
from ilqs.llm.base import LLMProvider

_log = get_logger("agents.reviewer")

BAR_MINUTES = timedelta(minutes=1)


class ReviewRun(BaseModel):
    """One review attempt, success or failure.

    Attributes:
        trade_id: The trade's own id (``Trade.client_id``).
        status: ``ok``, ``parse_error`` (invalid after the retry) or ``provider_error``.
        review: The review when ``status`` is ``ok``.
        error_code: Why it failed.
        attempts: Provider calls made (1 or 2).
        lessons_used: Trade ids whose lessons were shown to the model.
        produced_by: ``provider/model``.
    """

    trade_id: str
    status: Literal["ok", "parse_error", "provider_error"]
    review: TradeReview | None = None
    error_code: str | None = None
    attempts: int = 0
    lessons_used: list[str] = Field(default_factory=list)
    produced_by: str = ""


def format_bars(bars: Sequence[Bar]) -> str:
    """One line per bar: ``HH:MM o h l c v`` in Central Time, no dates."""
    return (
        "\n".join(
            f"{Anonymizer.clock_ct(b.ts)} {b.o:.2f} {b.h:.2f} {b.l:.2f} {b.c:.2f} {b.v:.0f}"
            for b in bars
        )
        or "(none)"
    )


def split_bars(bars: Sequence[Bar], trade: Trade) -> tuple[list[Bar], list[Bar]]:
    """Bars that closed by the entry, and bars from the entry bar on."""
    before = [b for b in bars if b.ts + BAR_MINUTES <= trade.entry_ts]
    after = [b for b in bars if b.ts + BAR_MINUTES > trade.entry_ts]
    return before, after


class TradeReviewer:
    """Reviews closed trades.

    Args:
        provider: The model.
        bars: 1-minute bar source (``get_bars``).
        memory: Lesson store; None disables memory.
        before_minutes: Minutes of bars shown before the entry.
        after_minutes: Minutes of bars shown after the exit.
        rules: Trader rules shown to the model (the desk rules by default).
        lessons_k: How many similar lessons to show.
        anonymizer: Hashes the trade id shown to the model.
    """

    def __init__(
        self,
        provider: LLMProvider,
        bars: BarSource,
        memory: LessonMemory | None = None,
        before_minutes: int = 30,
        after_minutes: int = 15,
        rules: str = DESK_RULES,
        lessons_k: int = 3,
        anonymizer: Anonymizer | None = None,
    ) -> None:
        self.provider = provider
        self.bars = bars
        self.memory = memory
        self.before = timedelta(minutes=before_minutes)
        self.after = timedelta(minutes=after_minutes)
        self.rules = rules
        self.lessons_k = lessons_k
        self.anon = anonymizer or Anonymizer()

    def fetch(self, trade: Trade) -> tuple[list[Bar], list[Bar]]:
        """Bars before the entry and from the entry to ``after_minutes`` past the exit."""
        start = trade.entry_ts - self.before
        end = trade.exit_ts + self.after
        return split_bars(self.bars.bars(start, end), trade)

    def prompt(
        self, trade: Trade, before: Sequence[Bar], after: Sequence[Bar], lessons: Sequence[str]
    ) -> str:
        """The review prompt. Contains no dates and no raw trade id."""
        facts = {k: v for k, v in self.anon.facts(trade).items() if not k.endswith("_ts")}
        return REVIEWER_PROMPT.substitute(
            trade=json.dumps(facts),
            bars_before=format_bars(before),
            bars_after=format_bars(after),
            rules=self.rules,
            lessons="\n".join(f"- {x}" for x in lessons) or "(none yet)",
            trade_id=facts["trade_id"],
        )

    def _ask(self, prompt: str) -> LLMResult:
        req = LLMRequest(
            system=REVIEWER_SYSTEM, prompt=prompt, schema_name="TradeReview", tag="trade_review"
        )
        return self.provider.complete(req)

    def review(self, trade: Trade) -> ReviewRun:
        """Review one closed trade and remember its lesson.

        Args:
            trade: The closed trade.

        Returns:
            A ``ReviewRun``; failures are data, never exceptions.
        """
        before, after = self.fetch(trade)
        feats = features_for(trade, before)
        similar = (
            self.memory.similar(feats, k=self.lessons_k, exclude=trade.client_id)
            if self.memory
            else []
        )
        prompt = self.prompt(trade, before, after, [s.lesson for s in similar])
        run = ReviewRun(
            trade_id=trade.client_id,
            status="ok",
            lessons_used=[s.trade_id for s in similar],
            produced_by=f"{self.provider.name}/{self.provider.model}",
        )
        res = self._ask(prompt)
        run.attempts = 1
        if res.status is LLMStatus.PARSE_ERROR:
            res = self._ask(prompt + RETRY_SUFFIX)
            run.attempts = 2
        if res.status is not LLMStatus.OK or res.parsed is None:
            run.status = "parse_error" if res.status is LLMStatus.PARSE_ERROR else "provider_error"
            run.error_code = res.error_code
            code = ErrorCode.__members__.get(res.error_code or "", ErrorCode.E_PROVIDER_ERROR)
            log_error(
                _log, code, "trade review failed", status=str(res.status), attempts=run.attempts
            )
            return run
        review = TradeReview.model_validate({**res.parsed, "trade_id": trade.client_id})
        run.review = review
        if self.memory is not None:
            self.memory.add(trade.client_id, feats, review.setup, review.lesson)
        return run
