"""The label files in labels/ must always be valid. Done means 20 rows each.

``label_set_status`` is the one check used for both the committed files (which
skip until Osamah has saved 20 rows) and a generated 20-row folder (which proves
a finished set passes). The repo tests only read the repo tree.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from ilqs.core.settings import REPO_ROOT
from ilqs.labels.schema import RagQuestionRow, ReviewScoreRow, note_ids
from ilqs.labels.store import TARGET_ROWS, CsvLabelStore

LABELS = REPO_ROOT / "labels"
NOTES = REPO_ROOT / "corpus" / "notes"
TABLES = ("reviews", "questions")


def label_set_status(store: CsvLabelStore, table: str) -> tuple[int, list[str]]:
    """(row count, problems) for one label set, with every validation rule applied."""
    file = store.REVIEW_FILE if table == "reviews" else store.QUESTION_FILE
    problems = store.validate()[file]
    return (0 if problems else len(getattr(store, table).rows())), problems


def repo_store() -> CsvLabelStore:
    return CsvLabelStore(LABELS, REPO_ROOT / "results", NOTES)


def test_repo_notes_corpus_has_notes() -> None:
    assert len(note_ids(NOTES)) >= 100


@pytest.mark.parametrize("table", TABLES)
def test_repo_label_file_is_valid(table: str) -> None:
    assert label_set_status(repo_store(), table)[1] == []


@pytest.mark.parametrize("table", TABLES)
def test_repo_label_set_reaches_target_rows(table: str) -> None:
    """Skips (with the count) until Osamah has saved 20 rows, then must pass."""
    n, _ = label_set_status(repo_store(), table)
    if n < TARGET_ROWS:
        pytest.skip(f"labels not finished: {table} has {n} of {TARGET_ROWS} rows")
    assert n >= TARGET_ROWS


def test_a_finished_twenty_row_set_passes_every_check(
    store: CsvLabelStore,
    review_row: Callable[..., ReviewScoreRow],
    question_row: Callable[..., RagQuestionRow],
) -> None:
    # Saved in a shuffled order, so the sorted-file rule is exercised too.
    for i in [*range(20, 0, -2), *range(1, 20, 2)]:
        scores = tuple((i + k) % 5 + 1 for k in range(5))
        store.save_review(review_row(review_id=f"r{i:03d}", scores=scores, note=f"note {i}"))
        store.save_question(question_row(question_id=f"q{i:03d}"))
    status = {t: label_set_status(store, t) for t in TABLES}
    assert status == {"reviews": (20, []), "questions": (20, [])}
    assert store.summary()["complete"] is True
    lines = store.reviews.path.read_text().splitlines()
    assert len(lines) == 21
    assert [ln.split(",")[0] for ln in lines[1:]] == [f"r{i:03d}" for i in range(1, 21)]


def test_nineteen_rows_is_not_complete(
    store: CsvLabelStore, review_row: Callable[..., ReviewScoreRow]
) -> None:
    for i in range(1, 20):
        store.save_review(review_row(review_id=f"r{i:03d}"))
    assert label_set_status(store, "reviews") == (19, [])
    assert store.summary()["complete"] is False


def test_status_reports_zero_rows_for_a_broken_file(store: CsvLabelStore) -> None:
    store.reviews.path.write_text(store.reviews.path.read_text() + "r001,osamah,9,3,3,3,3,,\n")
    assert label_set_status(store, "reviews") == (0, ["line 2: invalid value in setup_read"])
