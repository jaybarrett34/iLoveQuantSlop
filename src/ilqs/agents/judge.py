"""LLM judge: scores a ``TradeReview`` on the human rater's rubric.

The prompt embeds ``ilqs.labels.rubric.RUBRIC``, the exact text the human sees
in the Labels tab, anchors included, and asks for the five ``ReviewScores``
fields as whole numbers from 1 to 5. Nothing about the rubric is restated
here, so the judge and the human cannot drift apart.

Parsing is deterministic and strict (``parse_scores``): the first JSON object
in the reply text (or, when the text has none, the provider's structured
output) must hold every score key with a whole number from 1 to 5
(``4`` or ``4.0``; not ``"4"``, ``4.5`` or ``true``); extra keys are ignored.
Anything else is a ``parse_error`` result with the raw text kept, never an
exception, so failures are counted in the agreement analysis.

Report:
    LLM-as-judge (agents evaluation). Because the judge reads the same rubric
    and uses the same scales as the human, weighted Cohen's kappa between
    them measures judgment, not instructions. Results join
    ``labels/review_scores.csv`` by ``review_id``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel

from ilqs.agents.prompts import JUDGE_PROMPT, JUDGE_SYSTEM
from ilqs.core.errors import ErrorCode
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import LLMRequest, LLMStatus, ReviewScores, TradeReview
from ilqs.labels.rubric import RUBRIC
from ilqs.labels.schema import ReviewToScore
from ilqs.llm.base import LLMProvider, extract_json

_log = get_logger("agents.judge")

SCORE_KEYS: tuple[str, ...] = tuple(ReviewScores.model_fields)
SCORE_RANGE = range(1, 6)


class ScoreParseError(ValueError):
    """The judge's reply is not a valid set of rubric scores."""


def _score(key: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ScoreParseError(f"{key} must be a number, got {value!r}")
    if isinstance(value, float) and not value.is_integer():
        raise ScoreParseError(f"{key} must be a whole number, got {value!r}")
    if int(value) not in SCORE_RANGE:
        raise ScoreParseError(f"{key} must be 1 to 5, got {value!r}")
    return int(value)


def parse_scores(reply: str | Mapping[str, Any]) -> ReviewScores:
    """Strictly parse a judge reply into ``ReviewScores``.

    Args:
        reply: Raw model text (the first JSON object is used) or an already
            decoded object.

    Returns:
        The scores.

    Raises:
        ScoreParseError: No JSON object, a missing key, or a value that is not
            a whole number from 1 to 5.
    """
    obj = extract_json(reply) if isinstance(reply, str) else dict(reply)
    if obj is None:
        raise ScoreParseError("no JSON object in reply")
    missing = [k for k in SCORE_KEYS if k not in obj]
    if missing:
        raise ScoreParseError(f"missing keys: {', '.join(missing)}")
    return ReviewScores(**{k: _score(k, obj[k]) for k in SCORE_KEYS})


class JudgeResult(BaseModel):
    """One judge call.

    Attributes:
        review_id: The label id of the review (joins the human scores).
        status: ``ok``, ``parse_error`` or ``provider_error``.
        scores: Set when ``status`` is ``ok``.
        error_code: ``E_PARSE_SCHEMA`` or the provider's code.
        error_detail: Why parsing or the call failed.
        raw_text: The model's reply, kept for audit.
        produced_by: ``provider/model``.
    """

    review_id: str
    status: Literal["ok", "parse_error", "provider_error"]
    scores: ReviewScores | None = None
    error_code: str | None = None
    error_detail: str | None = None
    raw_text: str = ""
    produced_by: str = ""


def _reply_object(text: str, parsed: Mapping[str, Any] | None) -> str | Mapping[str, Any]:
    """The model's own JSON when the text has one; else the provider's structured output."""
    if extract_json(text) is not None or parsed is None:
        return text
    return parsed


def judge_prompt(review: TradeReview, trade: Mapping[str, Any] | None = None) -> str:
    """The judge prompt: the full rubric verbatim, the trade facts and the review."""
    body = review.model_dump(mode="json", exclude={"self_scores"})
    example = "{" + ", ".join(f'"{k}": <1-5>' for k in SCORE_KEYS) + "}"
    return JUDGE_PROMPT.substitute(
        rubric=RUBRIC.strip(),
        trade=json.dumps(dict(trade or {}), default=str),
        review=json.dumps(body),
        keys=", ".join(SCORE_KEYS),
        example=example,
    )


class Judge:
    """Scores trade reviews with an LLM on the shared rubric.

    Args:
        provider: The judging model.
    """

    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider

    def score(
        self,
        review: TradeReview,
        trade: Mapping[str, Any] | None = None,
        review_id: str | None = None,
    ) -> JudgeResult:
        """Score one review.

        The agent's own ``self_scores`` are never shown to the judge.

        Args:
            review: The review to grade.
            trade: Anonymized trade facts, as the human sees them.
            review_id: Label id; defaults to the review's ``trade_id``.

        Returns:
            A ``JudgeResult``; invalid output is ``parse_error``, not an exception.
        """
        rid = review_id or review.trade_id
        by = f"{self.provider.name}/{self.provider.model}"
        req = LLMRequest(
            system=JUDGE_SYSTEM,
            prompt=judge_prompt(review, trade),
            schema_name="ReviewScores",
            temperature=0.0 if self.provider.supports_temperature else None,
            tag="judge",
        )
        res = self.provider.complete(req)
        if res.status not in (LLMStatus.OK, LLMStatus.PARSE_ERROR):
            return JudgeResult(
                review_id=rid,
                status="provider_error",
                error_code=res.error_code,
                error_detail=res.error_detail,
                produced_by=by,
            )
        try:
            scores = parse_scores(_reply_object(res.text, res.parsed))
        except ScoreParseError as e:
            log_error(
                _log, ErrorCode.E_PARSE_SCHEMA, "judge reply invalid", review_id=rid, detail=str(e)
            )
            return JudgeResult(
                review_id=rid,
                status="parse_error",
                error_code=str(ErrorCode.E_PARSE_SCHEMA),
                error_detail=str(e),
                raw_text=res.text,
                produced_by=by,
            )
        return JudgeResult(
            review_id=rid, status="ok", scores=scores, raw_text=res.text, produced_by=by
        )

    def score_item(self, item: ReviewToScore) -> JudgeResult:
        """Score one queued review exactly as the human sees it."""
        return self.score(item.review, item.trade, review_id=item.review_id)
