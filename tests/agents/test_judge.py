"""LLM judge: the human's rubric verbatim, strict parsing, failures as data."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from ilqs.agents.judge import Judge, ScoreParseError, judge_prompt, parse_scores
from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus, ReviewScores, TradeReview
from ilqs.labels.rubric import DIMENSIONS, RUBRIC
from ilqs.labels.schema import ReviewToScore
from ilqs.llm.base import FakeProvider, ProviderFailure

SCORES = {"setup_read": 4, "execution": 3, "rule_adherence": 5, "lesson_quality": 2, "overall": 3}


def _review(self_scores: ReviewScores | None = None) -> TradeReview:
    return TradeReview(
        trade_id="t1",
        setup="Pullback to EMA20.",
        execution="Clean entry.",
        mistakes="None.",
        lesson="Wait for the 09:00 bar.",
        self_scores=self_scores,
    )


def test_prompt_contains_the_rubric_and_every_anchor_verbatim() -> None:
    prompt = judge_prompt(_review(), {"side": "buy"})
    assert RUBRIC.strip() in prompt
    for dim in DIMENSIONS:
        for text in dim.anchors.values():
            assert text in prompt


def test_self_scores_are_hidden_from_the_judge() -> None:
    sneaky = ReviewScores(setup_read=1, execution=1, rule_adherence=1, lesson_quality=1, overall=1)
    assert "self_scores" not in judge_prompt(_review(sneaky))


def test_valid_reply_with_prose_and_extra_keys_parses() -> None:
    reply = "Here you go:\n" + json.dumps({**SCORES, "why": "ok"})
    assert parse_scores(reply).model_dump() == SCORES


@pytest.mark.parametrize(
    "bad",
    [
        {**SCORES, "overall": 4.5},
        {**SCORES, "overall": "4"},
        {**SCORES, "overall": 6},
        {**SCORES, "overall": True},
        {k: v for k, v in SCORES.items() if k != "lesson_quality"},
    ],
)
def test_invalid_scores_are_rejected(bad: dict[str, Any]) -> None:
    with pytest.raises(ScoreParseError):
        parse_scores(json.dumps(bad))


def test_judge_returns_scores(scripted: Callable[..., Any]) -> None:
    result = Judge(scripted([json.dumps(SCORES)])).score(_review(), review_id="r00000001")
    assert result.status == "ok"
    assert result.scores is not None
    assert result.scores.model_dump() == SCORES
    assert result.review_id == "r00000001"


def test_invalid_output_becomes_parse_error_with_raw_text(scripted: Callable[..., Any]) -> None:
    result = Judge(scripted(["I would give it a four."])).score(_review())
    assert result.status == "parse_error"
    assert result.error_code == str(ErrorCode.E_PARSE_SCHEMA)
    assert result.raw_text == "I would give it a four."
    assert result.scores is None


def test_provider_failure_becomes_provider_error() -> None:
    class Down(FakeProvider):
        def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
            raise ProviderFailure(LLMStatus.RATE_LIMITED, ErrorCode.E_PROVIDER_RATE_LIMIT, "429")

    result = Judge(Down()).score(_review())
    assert (result.status, result.error_code) == ("provider_error", "E_PROVIDER_RATE_LIMIT")


def test_score_item_shows_the_same_trade_facts_as_the_human(
    scripted: Callable[..., Any],
) -> None:
    llm = scripted([json.dumps(SCORES)])
    item = ReviewToScore(
        review_id="r00000002",
        review=_review(),
        trade={"entry_ct": "09:41", "exit_reason": "stop_loss"},
    )
    result = Judge(llm).score_item(item)
    assert result.review_id == "r00000002"
    assert '"entry_ct": "09:41"' in llm.calls[0].prompt
