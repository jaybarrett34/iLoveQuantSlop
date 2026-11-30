"""Row schemas for the human label CSVs, and a validator for whole files.

Two label sets live in ``labels/``:

- ``review_scores.csv``: one human score of one trade review, on the five
  ``ReviewScores`` dimensions.
- ``rag_questions.csv``: one research question and the notes in
  ``corpus/notes/`` that answer it.

A note id is the note's file name without ``.md`` (for example
``82-the-15m-lean``).

Report:
    Human labels (RAG and agents modules). These are the ground truth for
    retrieval recall@k and MRR and for judge versus human agreement. The
    validator keeps them clean enough to trust: allowed values only, unique and
    sorted ids, and every cited note must exist.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, ClassVar, Self

from pydantic import Field, ValidationError, field_validator

from ilqs.core.models import Frozen, ReviewScores, TradeReview

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$"
RATER_PATTERN = r"^[a-z][a-z0-9_]{0,31}$"
NOTE_LIST_SEP = ";"
SCORE_FIELDS: tuple[str, ...] = tuple(ReviewScores.model_fields)


def one_line(text: str) -> str:
    """Collapse all whitespace, newlines included, so a CSV row stays on one line."""
    return re.sub(r"\s+", " ", text).strip()


class LabelRow(Frozen):
    """Base for one CSV row. Subclasses declare the columns and the id column."""

    COLUMNS: ClassVar[tuple[str, ...]]
    ID_COLUMN: ClassVar[str]

    @property
    def row_id(self) -> str:
        return str(getattr(self, self.ID_COLUMN))

    def to_record(self) -> dict[str, str]:
        """The row as CSV cells, keyed by column name."""
        raise NotImplementedError

    def same_content(self, other: LabelRow) -> bool:
        """True when both rows hold the same label, ignoring when it was saved."""
        mine, theirs = self.to_record(), other.to_record()
        mine.pop("saved_at", None)
        theirs.pop("saved_at", None)
        return type(self) is type(other) and mine == theirs

    @classmethod
    def from_record(cls, record: Mapping[str, str]) -> Self:
        """Parse CSV cells. Raises ``ValidationError`` on bad values."""
        raise NotImplementedError


class ReviewScoreRow(LabelRow):
    """A human score for one trade review. Columns match ``review_scores.csv``."""

    COLUMNS: ClassVar[tuple[str, ...]] = ("review_id", "rater", *SCORE_FIELDS, "note", "saved_at")
    ID_COLUMN: ClassVar[str] = "review_id"

    review_id: str = Field(pattern=ID_PATTERN)
    rater: str = Field(pattern=RATER_PATTERN)
    scores: ReviewScores
    note: str = Field(default="", max_length=1000)
    saved_at: str = ""

    @field_validator("note", mode="before")
    @classmethod
    def _note_one_line(cls, v: object) -> object:
        return one_line(v) if isinstance(v, str) else v

    def to_record(self) -> dict[str, str]:
        cells = {k: str(v) for k, v in self.scores.model_dump().items()}
        return {
            "review_id": self.review_id,
            "rater": self.rater,
            **cells,
            "note": self.note,
            "saved_at": self.saved_at,
        }

    @classmethod
    def from_record(cls, record: Mapping[str, str]) -> Self:
        scores = ReviewScores.model_validate(
            {k: _int_cell(record.get(k, "")) for k in SCORE_FIELDS}
        )
        return cls(
            review_id=record.get("review_id", ""),
            rater=record.get("rater", ""),
            scores=scores,
            note=record.get("note", ""),
            saved_at=record.get("saved_at", ""),
        )


class RagQuestionRow(LabelRow):
    """A research question and the note ids that answer it. Columns match ``rag_questions.csv``."""

    COLUMNS: ClassVar[tuple[str, ...]] = (
        "question_id",
        "question",
        "relevant_note_ids",
        "rater",
        "saved_at",
    )
    ID_COLUMN: ClassVar[str] = "question_id"

    question_id: str = Field(pattern=ID_PATTERN)
    question: str = Field(min_length=10, max_length=500)
    relevant_note_ids: tuple[str, ...] = Field(min_length=1, max_length=10)
    rater: str = Field(pattern=RATER_PATTERN)
    saved_at: str = ""

    @field_validator("question", mode="before")
    @classmethod
    def _question_one_line(cls, v: object) -> object:
        return one_line(v) if isinstance(v, str) else v

    @field_validator("relevant_note_ids")
    @classmethod
    def _distinct(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(v)) != len(v):
            raise ValueError("relevant_note_ids has duplicates")
        return v

    def to_record(self) -> dict[str, str]:
        return {
            "question_id": self.question_id,
            "question": self.question,
            "relevant_note_ids": NOTE_LIST_SEP.join(self.relevant_note_ids),
            "rater": self.rater,
            "saved_at": self.saved_at,
        }

    @classmethod
    def from_record(cls, record: Mapping[str, str]) -> Self:
        ids = tuple(x.strip() for x in record.get("relevant_note_ids", "").split(NOTE_LIST_SEP))
        return cls(
            question_id=record.get("question_id", ""),
            question=record.get("question", ""),
            relevant_note_ids=tuple(x for x in ids if x),
            rater=record.get("rater", ""),
            saved_at=record.get("saved_at", ""),
        )


class ReviewToScore(Frozen):
    """One line of ``labels/reviews_to_score.jsonl``: a review waiting for a human score.

    ``trade`` holds the anonymized facts the rater needs (side, entry and exit
    price and time, exit reason, P&L in ticks). ``produced_by`` names the
    provider and model that wrote the review.
    """

    review_id: str = Field(pattern=ID_PATTERN)
    review: TradeReview
    trade: dict[str, Any] = Field(default_factory=dict)
    produced_by: str = ""


def _int_cell(cell: str) -> int | str:
    """Parse a score cell. Returns the raw text when it is not a whole number, so
    validation reports it instead of silently truncating "4.5" to 4."""
    s = cell.strip()
    return int(s) if re.fullmatch(r"[0-9]+", s) else s


def note_ids(notes_dir: Path) -> frozenset[str]:
    """Ids of the notes that may be cited: every ``*.md`` stem except ``README``."""
    return frozenset(p.stem for p in notes_dir.glob("*.md") if p.stem.lower() != "readme")


def validate_rows(
    row_type: type[LabelRow],
    records: Iterable[Mapping[str, str]],
    header: Iterable[str] | None = None,
    known_notes: frozenset[str] | None = None,
) -> list[str]:
    """Check label rows and return one plain-English problem per line (empty means valid).

    Args:
        row_type: ``ReviewScoreRow`` or ``RagQuestionRow``.
        records: Rows as read by ``csv.DictReader``.
        header: The file's header, checked against ``row_type.COLUMNS`` when given.
        known_notes: Allowed note ids for ``RagQuestionRow``; skipped when ``None``.

    Returns:
        Problems such as bad values, duplicate ids, unsorted rows, unknown notes.
    """
    problems: list[str] = []
    if header is not None and tuple(header) != row_type.COLUMNS:
        problems.append(f"header is {list(header)}, expected {list(row_type.COLUMNS)}")
    ids: list[str] = []
    for line_no, rec in enumerate(records, start=2):
        try:
            row = row_type.from_record(rec)
        except ValidationError as e:
            fields = ", ".join(".".join(str(p) for p in err["loc"]) for err in e.errors())
            problems.append(f"line {line_no}: invalid value in {fields}")
            continue
        ids.append(row.row_id)
        if known_notes is not None and isinstance(row, RagQuestionRow):
            unknown = sorted(set(row.relevant_note_ids) - known_notes)
            if unknown:
                problems.append(f"line {line_no}: unknown note ids {unknown}")
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        problems.append(f"duplicate ids {dupes}")
    if ids != sorted(ids):
        problems.append("rows are not sorted by id")
    return problems


def validate_file(
    row_type: type[LabelRow], path: Path, known_notes: frozenset[str] | None = None
) -> list[str]:
    """``validate_rows`` on a CSV file. A missing file is a problem, not an exception."""
    if not path.exists():
        return [f"{path.name} does not exist"]
    raw = path.read_bytes()
    problems = ["file has CRLF line endings, expected LF"] if b"\r\n" in raw else []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        problems += validate_rows(row_type, rows, reader.fieldnames or [], known_notes)
    return problems
