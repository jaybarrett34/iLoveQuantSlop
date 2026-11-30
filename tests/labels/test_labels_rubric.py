"""The rubric must score exactly the ReviewScores dimensions, with anchors at 1, 3 and 5."""

from __future__ import annotations

import pytest

from ilqs.core.models import ReviewScores
from ilqs.labels.rubric import DIMENSIONS, RUBRIC, parse_rubric

GOOD_SECTION = """## setup_read
Title: Setup read
Field: `setup`
Question: Is the setup read right?

- 1: bad
- 3: middling
- 5: good
"""


def test_rubric_dimensions_match_review_scores_fields_in_order() -> None:
    assert [d.key for d in DIMENSIONS] == list(ReviewScores.model_fields)


def test_every_dimension_has_anchors_for_1_3_and_5() -> None:
    for d in DIMENSIONS:
        assert {1, 3, 5} <= set(d.anchors), d.key
        assert all(len(t) > 20 for t in d.anchors.values()), d.key


def test_rubric_covers_every_text_field_of_trade_review() -> None:
    covered = {f for d in DIMENSIONS for f in d.fields}
    assert covered == {"setup", "execution", "mistakes", "rule_violations", "lesson"}


def test_rubric_text_contains_each_anchor_verbatim() -> None:
    for d in DIMENSIONS:
        for level, text in d.anchors.items():
            assert f"- {level}: {text}" in RUBRIC


def test_parse_rubric_accepts_a_complete_section() -> None:
    (dim,) = parse_rubric(GOOD_SECTION)
    assert (dim.key, dim.fields, dim.anchors[3]) == ("setup_read", ("setup",), "middling")


def test_parse_rubric_rejects_a_section_missing_an_anchor() -> None:
    with pytest.raises(ValueError, match="anchor 3"):
        parse_rubric(GOOD_SECTION.replace("- 3: middling\n", ""))


def test_parse_rubric_rejects_an_unknown_review_field() -> None:
    with pytest.raises(ValueError, match="unknown review fields"):
        parse_rubric(GOOD_SECTION.replace("`setup`", "`vibes`"))
