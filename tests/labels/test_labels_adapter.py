"""LabelsStore: the API-facing adapter the Labels tab saves through."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ilqs.core.errors import IlqsError
from ilqs.core.models import ReviewScores, TradeReview
from ilqs.core.settings import Settings
from ilqs.labels.schema import ReviewToScore
from ilqs.labels.store import LabelsStore

UI_REVIEW = {
    "trade_id": "r002",
    "setup_read": 4,
    "execution": 3,
    "rule_adherence": 5,
    "lesson_quality": 2,
    "overall": 3,
    "note": "good read,\nweak lesson",
}


@pytest.fixture
def labels(settings: Settings, notes_dir: Path) -> LabelsStore:
    return LabelsStore(settings.model_copy(update={"notes_dir": notes_dir}))


def test_ui_review_row_is_written_in_csv_columns(labels: LabelsStore) -> None:
    assert labels.save_row("review_scores", UI_REVIEW) == 1
    lines = labels.store.reviews.path.read_text().splitlines()
    assert len(lines) == 2  # the newline in the note was collapsed: still one row, one line
    assert lines[1].startswith('r002,osamah,4,3,5,2,3,"good read, weak lesson",')


def test_ui_question_row_accepts_a_list_or_a_semicolon_string(labels: LabelsStore) -> None:
    q = "Does the 15 minute lean predict the next hour?"
    labels.save_row(
        "rag_questions", {"id": "q002", "question": q, "relevant_notes": ["82-the-15m-lean"]}
    )
    n = labels.save_row(
        "rag_questions",
        {"id": "q001", "question": q, "relevant_notes": "01-evidence-base;82-the-15m-lean"},
    )
    assert n == 2
    rows = labels.read("rag_questions")
    assert [(r["id"], r["relevant_note_ids"]) for r in rows] == [
        ("q001", "01-evidence-base;82-the-15m-lean"),
        ("q002", "82-the-15m-lean"),
    ]


def test_missing_score_is_rejected_with_the_field_name(labels: LabelsStore) -> None:
    row = {k: v for k, v in UI_REVIEW.items() if k != "overall"}
    with pytest.raises(IlqsError, match="overall"):
        labels.save_row("review_scores", row)
    assert labels.read("review_scores") == []


def test_question_citing_an_unknown_note_is_rejected(labels: LabelsStore) -> None:
    row = {"id": "q001", "question": "What about the open?", "relevant_notes": ["99-nope"]}
    with pytest.raises(IlqsError, match="unknown note ids"):
        labels.save_row("rag_questions", row)


def test_unknown_label_set_is_rejected(labels: LabelsStore) -> None:
    with pytest.raises(IlqsError, match="unknown label set"):
        labels.save_row("../secrets", UI_REVIEW)


def test_explicit_rater_wins_over_the_default(labels: LabelsStore) -> None:
    labels.save_row("review_scores", {**UI_REVIEW, "rater": "camden"})
    assert labels.read("review_scores")[0]["rater"] == "camden"


def test_review_view_pairs_queue_items_with_saved_rows_and_the_rubric(
    labels: LabelsStore,
) -> None:
    review = TradeReview(trade_id="t9", setup="s", execution="e", mistakes="m", lesson="l")
    queue = labels.store.labels_dir / labels.store.QUEUE_FILE
    queue.write_text(ReviewToScore(review_id="r002", review=review).model_dump_json() + "\n")
    labels.save_row("review_scores", UI_REVIEW)
    view = labels.view("review_scores")
    assert [i["trade_id"] for i in view["items"]] == ["r002"]
    assert view["rows"][0]["trade_id"] == "r002"
    assert view["rows"][0]["rule_adherence"] == 5
    assert [d["key"] for d in view["rubric"]] == list(ReviewScores.model_fields)
    assert view["target"] == 20


def test_question_view_lists_notes_with_titles(labels: LabelsStore) -> None:
    notes = labels.view("rag_questions")["notes"]
    assert notes[0] == {"id": "01-evidence-base", "title": "01-evidence-base"}
    assert [n["id"] for n in notes] == [
        "01-evidence-base",
        "82-the-15m-lean",
        "88-the-cost-was-too-high",
    ]


def test_export_writes_the_summary_file(labels: LabelsStore) -> None:
    labels.save_row("review_scores", UI_REVIEW)
    out = labels.export()
    data = json.loads(Path(out["path"]).read_text())
    assert out["ok"] is True
    assert data["review_scores"]["dimensions"]["rule_adherence"]["counts"]["5"] == 1
