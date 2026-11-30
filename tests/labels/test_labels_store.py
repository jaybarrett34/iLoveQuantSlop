"""CsvLabelStore: round trip, sorted upsert, one-line diffs, summary export."""

from __future__ import annotations

import difflib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ilqs.core.errors import IlqsError
from ilqs.core.models import TradeReview
from ilqs.core.settings import Settings
from ilqs.labels.schema import RagQuestionRow, ReviewScoreRow, ReviewToScore
from ilqs.labels.store import CsvLabelStore

MakeReview = Callable[..., ReviewScoreRow]
MakeQuestion = Callable[..., RagQuestionRow]


def changed_lines(before: str, after: str) -> tuple[int, int]:
    """(removed, added) line counts, the way ``git diff`` counts them."""
    diff = list(difflib.ndiff(before.splitlines(), after.splitlines()))
    return sum(d.startswith("- ") for d in diff), sum(d.startswith("+ ") for d in diff)


def test_ensure_creates_header_only_files(store: CsvLabelStore) -> None:
    assert store.reviews.path.read_text() == (
        "review_id,rater,setup_read,execution,rule_adherence,lesson_quality,overall,note,saved_at\n"
    )
    assert store.questions.path.read_text() == (
        "question_id,question,relevant_note_ids,rater,saved_at\n"
    )


def test_saved_review_round_trips(
    store: CsvLabelStore, review_row: MakeReview, fixed_now: datetime
) -> None:
    row = review_row(scores=(1, 2, 3, 4, 5), note="stop was too tight")
    store.save_review(row)
    assert store.reviews.rows() == [row.model_copy(update={"saved_at": fixed_now.isoformat()})]


def test_saved_question_round_trips(store: CsvLabelStore, question_row: MakeQuestion) -> None:
    row = question_row(notes=("82-the-15m-lean", "88-the-cost-was-too-high"))
    store.save_question(row)
    (back,) = store.questions.rows()
    assert back.relevant_note_ids == ("82-the-15m-lean", "88-the-cost-was-too-high")


def test_rows_are_written_sorted_whatever_the_save_order(
    store: CsvLabelStore, review_row: MakeReview
) -> None:
    for rid in ("r003", "r001", "r002"):
        store.save_review(review_row(review_id=rid))
    assert [r.review_id for r in store.reviews.rows()] == ["r001", "r002", "r003"]


def test_inserting_a_row_in_the_middle_adds_exactly_one_line(
    store: CsvLabelStore, review_row: MakeReview
) -> None:
    store.save_review(review_row(review_id="r001"))
    store.save_review(review_row(review_id="r003"))
    before = store.reviews.path.read_text()
    store.save_review(review_row(review_id="r002"))
    assert changed_lines(before, store.reviews.path.read_text()) == (0, 1)


def test_updating_a_row_changes_exactly_one_line(
    store: CsvLabelStore, review_row: MakeReview
) -> None:
    for rid in ("r001", "r002", "r003"):
        store.save_review(review_row(review_id=rid))
    before = store.reviews.path.read_text()
    store.save_review(review_row(review_id="r002", scores=(5, 5, 5, 5, 5)))
    assert changed_lines(before, store.reviews.path.read_text()) == (1, 1)
    assert store.reviews.get("r002").scores.overall == 5  # type: ignore[union-attr]


def test_note_with_newline_and_comma_stays_on_one_line(
    store: CsvLabelStore, review_row: MakeReview
) -> None:
    store.save_review(review_row(note='entry late,\nstop "fine"\r\n'))
    raw = store.reviews.path.read_bytes()
    assert raw.count(b"\n") == 2
    assert b"\r" not in raw
    assert store.reviews.rows()[0].note == 'entry late, stop "fine"'


def test_save_question_rejects_an_unknown_note(
    store: CsvLabelStore, question_row: MakeQuestion
) -> None:
    with pytest.raises(IlqsError, match="unknown note ids"):
        store.save_question(question_row(notes=("not-a-note",)))
    assert store.questions.rows() == []


def test_a_hand_broken_file_raises_data_invalid(store: CsvLabelStore) -> None:
    with store.reviews.path.open("a") as f:
        f.write("r001,osamah,9,3,3,3,3,,\n")
    with pytest.raises(IlqsError, match="E_DATA_INVALID"):
        store.reviews.rows()


def test_pending_skips_reviews_this_rater_already_scored(
    store: CsvLabelStore, review_row: MakeReview
) -> None:
    review = TradeReview(trade_id="t1", setup="s", execution="e", mistakes="m", lesson="l")
    lines = [ReviewToScore(review_id=r, review=review).model_dump_json() for r in ("r001", "r002")]
    (store.labels_dir / store.QUEUE_FILE).write_text("\n".join(lines) + "\n\n")
    store.save_review(review_row(review_id="r001"))
    assert [q.review_id for q in store.pending("osamah")] == ["r002"]
    assert [q.review_id for q in store.pending("someone_else")] == ["r001", "r002"]


def test_export_summary_reports_counts_and_means(
    store: CsvLabelStore, review_row: MakeReview, question_row: MakeQuestion
) -> None:
    store.save_review(review_row(review_id="r001", scores=(2, 3, 4, 5, 1)))
    store.save_review(review_row(review_id="r002", scores=(5, 3, 4, 1, 1)))
    store.save_question(question_row(question_id="q001", notes=("82-the-15m-lean",)))
    store.save_question(
        question_row(question_id="q002", notes=("82-the-15m-lean", "01-evidence-base"))
    )
    path = store.export_summary()
    assert path == store.results_dir / "labels_summary.json"
    data = json.loads(path.read_text())
    setup = data["review_scores"]["dimensions"]["setup_read"]
    # Hand values: setup_read scores are 2 and 5, so mean 3.5 with one count each.
    assert (setup["n"], setup["mean"]) == (2, 3.5)
    assert setup["counts"] == {"1": 0, "2": 1, "3": 0, "4": 0, "5": 1}
    assert data["rag_questions"]["mean_relevant_notes"] == 1.5  # (1 + 2) / 2
    assert data["rag_questions"]["distinct_notes_cited"] == 2
    assert data["complete"] is False


def test_export_summary_is_deterministic(store: CsvLabelStore, review_row: MakeReview) -> None:
    store.save_review(review_row())
    first = store.export_summary().read_text()
    assert store.export_summary().read_text() == first


def test_store_from_settings_uses_settings_paths(tmp_path: Path) -> None:
    s = Settings(labels_dir=tmp_path / "l", results_dir=tmp_path / "r", notes_dir=tmp_path / "n")
    store = CsvLabelStore.from_settings(s)
    assert (store.reviews.path, store.results_dir) == (
        tmp_path / "l" / "review_scores.csv",
        tmp_path / "r",
    )


def test_resaving_an_unchanged_row_leaves_the_file_byte_identical(
    settings: Settings, notes_dir: Path, review_row: MakeReview
) -> None:
    ticks = iter([datetime(2026, 12, 1, 18, m, tzinfo=UTC) for m in range(3)])
    store = CsvLabelStore(settings.labels_dir, settings.results_dir, notes_dir, lambda: next(ticks))
    first = store.save_review(review_row(review_id="r001", note="late entry"))
    before = store.reviews.path.read_bytes()
    again = store.save_review(review_row(review_id="r001", note="late entry"))
    assert store.reviews.path.read_bytes() == before
    assert again.saved_at == first.saved_at


def test_resaving_a_changed_row_restamps_saved_at(
    settings: Settings, notes_dir: Path, review_row: MakeReview
) -> None:
    ticks = iter([datetime(2026, 12, 1, 18, m, tzinfo=UTC) for m in range(3)])
    store = CsvLabelStore(settings.labels_dir, settings.results_dir, notes_dir, lambda: next(ticks))
    store.save_review(review_row(review_id="r001", note="late entry"))
    store.save_review(review_row(review_id="r001", note="late entry, stop too tight"))
    (row,) = store.reviews.rows()
    assert (row.note, row.saved_at) == ("late entry, stop too tight", "2026-12-01T18:01:00+00:00")
