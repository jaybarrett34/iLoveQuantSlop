"""Fixtures for the label tests: a tiny notes corpus and a store with a fixed clock."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ilqs.core.models import ReviewScores
from ilqs.core.settings import Settings
from ilqs.labels.schema import RagQuestionRow, ReviewScoreRow
from ilqs.labels.store import CsvLabelStore

FIXED_NOW = datetime(2026, 12, 1, 18, 30, tzinfo=UTC)
NOTE_STEMS = ("01-evidence-base", "82-the-15m-lean", "88-the-cost-was-too-high")


@pytest.fixture
def notes_dir(tmp_path: Path) -> Path:
    d = tmp_path / "notes"
    d.mkdir()
    for stem in (*NOTE_STEMS, "README"):
        (d / f"{stem}.md").write_text(f"# {stem}\n")
    return d


@pytest.fixture
def fixed_now() -> datetime:
    return FIXED_NOW


@pytest.fixture
def store(settings: Settings, notes_dir: Path) -> CsvLabelStore:
    s = CsvLabelStore(settings.labels_dir, settings.results_dir, notes_dir, clock=lambda: FIXED_NOW)
    s.ensure()
    return s


@pytest.fixture
def review_row() -> Callable[..., ReviewScoreRow]:
    def make(
        review_id: str = "r001",
        scores: tuple[int, ...] = (3, 3, 3, 3, 3),
        note: str = "",
        rater: str = "osamah",
    ) -> ReviewScoreRow:
        fields = dict(zip(ReviewScores.model_fields, scores, strict=True))
        return ReviewScoreRow(
            review_id=review_id, rater=rater, scores=ReviewScores(**fields), note=note
        )

    return make


@pytest.fixture
def question_row() -> Callable[..., RagQuestionRow]:
    def make(
        question_id: str = "q001",
        notes: tuple[str, ...] = ("82-the-15m-lean",),
        question: str = "Does a 15 minute lean predict the next hour?",
    ) -> RagQuestionRow:
        return RagQuestionRow(
            question_id=question_id, question=question, relevant_note_ids=notes, rater="osamah"
        )

    return make


@pytest.fixture
def write_csv(tmp_path: Path) -> Callable[[str], Path]:
    """Write raw CSV text (LF endings unless the text says otherwise) to a temp file."""

    def write(text: str) -> Path:
        p = tmp_path / "labels_under_test.csv"
        p.write_bytes(text.encode("utf-8"))
        return p

    return write
