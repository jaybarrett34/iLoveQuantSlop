"""CSV storage for human labels, built so each save is a one-line git diff.

Rules every write follows: rows are upserted by id (one score per review id
and one row per question id, whoever the rater), kept sorted by id, written
with LF endings and minimal quoting, and replaced atomically. A changed score
changes one line; a new score adds one line.

``LabelsStore`` adapts this store to the API's ``LabelsStore`` protocol, so the
app's Labels tab saves through the same rules.

Report:
    Human evaluation data path (RAG and agents modules). The Labels tab saves
    through this store; ``export_summary`` writes ``results/labels_summary.json``
    with counts and per-dimension score distributions, all computed in code.
"""

from __future__ import annotations

import csv
import json
import os
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Generic, TypeVar

from pydantic import ValidationError

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import ReviewScores
from ilqs.core.settings import Settings
from ilqs.labels.rubric import DIMENSIONS
from ilqs.labels.schema import (
    NOTE_LIST_SEP,
    SCORE_FIELDS,
    LabelRow,
    RagQuestionRow,
    ReviewScoreRow,
    ReviewToScore,
    note_ids,
    validate_file,
)

RowT = TypeVar("RowT", bound=LabelRow)

TARGET_ROWS = 20
"""Rows per label set that count as done (PRD section 7)."""


def utc_now() -> datetime:
    return datetime.now(UTC)


class CsvTable(Generic[RowT]):
    """One label CSV: read, upsert by id, keep sorted, write atomically."""

    def __init__(self, path: Path, row_type: type[RowT]) -> None:
        self.path = path
        self.row_type = row_type

    def ensure(self) -> None:
        """Create the file with only its header if it does not exist."""
        if not self.path.exists():
            self._write([])

    def rows(self) -> list[RowT]:
        """All rows in file order. Raises ``IlqsError(E_DATA_INVALID)`` on a bad file."""
        if not self.path.exists():
            return []
        problems = validate_file(self.row_type, self.path)
        if problems:
            raise IlqsError(
                ErrorCode.E_DATA_INVALID,
                f"{self.path.name}: {problems[0]}",
                path=str(self.path),
                problems=problems,
            )
        with self.path.open(newline="", encoding="utf-8") as f:
            return [self.row_type.from_record(r) for r in csv.DictReader(f)]

    def get(self, row_id: str) -> RowT | None:
        return next((r for r in self.rows() if r.row_id == row_id), None)

    def upsert(self, row: RowT) -> RowT:
        """Insert or replace the row with the same id, then rewrite the file sorted.

        Saving a row whose label is unchanged is a no-op: the file is not touched
        and the stored row (with its original ``saved_at``) is returned. So
        pressing Save twice never makes a git diff.
        """
        by_id = {r.row_id: r for r in self.rows()}
        old = by_id.get(row.row_id)
        if old is not None and old.same_content(row):
            return old
        by_id[row.row_id] = row
        self._write([by_id[k] for k in sorted(by_id)])
        return row

    def _write(self, rows: list[RowT]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=f".{self.path.name}.")
        try:
            with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
                w.writerow(self.row_type.COLUMNS)
                for r in rows:
                    rec = r.to_record()
                    w.writerow([rec[c] for c in self.row_type.COLUMNS])
            os.chmod(tmp, 0o644)  # mkstemp creates 0600; label files are shared via git
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise


class CsvLabelStore:
    """Both label sets plus the review queue and the summary export.

    Args:
        labels_dir: Folder holding the CSVs and ``reviews_to_score.jsonl``.
        results_dir: Folder ``export_summary`` writes into.
        notes_dir: The RAG corpus; question rows may only cite notes found here.
        clock: Source of ``saved_at`` stamps. Tests pass a fixed clock.
    """

    REVIEW_FILE = "review_scores.csv"
    QUESTION_FILE = "rag_questions.csv"
    QUEUE_FILE = "reviews_to_score.jsonl"
    SUMMARY_FILE = "labels_summary.json"

    def __init__(
        self,
        labels_dir: Path,
        results_dir: Path,
        notes_dir: Path,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.labels_dir = labels_dir
        self.results_dir = results_dir
        self.notes_dir = notes_dir
        self._clock = clock
        self.reviews: CsvTable[ReviewScoreRow] = CsvTable(
            labels_dir / self.REVIEW_FILE, ReviewScoreRow
        )
        self.questions: CsvTable[RagQuestionRow] = CsvTable(
            labels_dir / self.QUESTION_FILE, RagQuestionRow
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> CsvLabelStore:
        return cls(settings.labels_dir, settings.results_dir, settings.notes_dir)

    def ensure(self) -> None:
        """Create any missing CSV with its header, and an empty review queue."""
        self.reviews.ensure()
        self.questions.ensure()
        queue = self.labels_dir / self.QUEUE_FILE
        if not queue.exists():
            queue.write_text("", encoding="utf-8")

    def _stamp(self) -> str:
        return self._clock().astimezone(UTC).isoformat(timespec="seconds")

    def save_review(self, row: ReviewScoreRow) -> ReviewScoreRow:
        """Upsert one human score, stamping ``saved_at``."""
        return self.reviews.upsert(row.model_copy(update={"saved_at": self._stamp()}))

    def save_question(self, row: RagQuestionRow) -> RagQuestionRow:
        """Upsert one research question. Every cited note must exist in the corpus."""
        unknown = sorted(set(row.relevant_note_ids) - note_ids(self.notes_dir))
        if unknown:
            raise IlqsError(
                ErrorCode.E_DATA_INVALID, f"unknown note ids {unknown}", question_id=row.question_id
            )
        return self.questions.upsert(row.model_copy(update={"saved_at": self._stamp()}))

    def queue(self) -> list[ReviewToScore]:
        """Reviews written by the trade-review agent for humans to score."""
        path = self.labels_dir / self.QUEUE_FILE
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8").splitlines()
        return [ReviewToScore.model_validate_json(x) for x in lines if x.strip()]

    def pending(self, rater: str) -> list[ReviewToScore]:
        """Queued reviews this rater has not scored yet, in queue order."""
        done = {r.review_id for r in self.reviews.rows() if r.rater == rater}
        return [q for q in self.queue() if q.review_id not in done]

    def validate(self) -> dict[str, list[str]]:
        """Problems per file; an empty list means the file is valid."""
        return {
            self.REVIEW_FILE: validate_file(ReviewScoreRow, self.reviews.path),
            self.QUESTION_FILE: validate_file(
                RagQuestionRow, self.questions.path, note_ids(self.notes_dir)
            ),
        }

    def summary(self) -> dict[str, Any]:
        """Counts and score distributions for the report. Deterministic: no timestamps."""
        problems = self.validate()
        reviews = [] if problems[self.REVIEW_FILE] else self.reviews.rows()
        questions = [] if problems[self.QUESTION_FILE] else self.questions.rows()
        dims: dict[str, Any] = {}
        for d in SCORE_FIELDS:
            vals = [getattr(r.scores, d) for r in reviews]
            dims[d] = {
                "n": len(vals),
                "mean": round(sum(vals) / len(vals), 3) if vals else None,
                "counts": {str(k): vals.count(k) for k in range(1, 6)},
            }
        cited = [n for q in questions for n in q.relevant_note_ids]
        return {
            "target_rows": TARGET_ROWS,
            "review_scores": {
                "n_rows": len(reviews),
                "raters": dict(sorted(Counter(r.rater for r in reviews).items())),
                "dimensions": dims,
            },
            "rag_questions": {
                "n_rows": len(questions),
                "raters": dict(sorted(Counter(q.rater for q in questions).items())),
                "mean_relevant_notes": round(len(cited) / len(questions), 3) if questions else None,
                "distinct_notes_cited": len(set(cited)),
            },
            "complete": len(reviews) >= TARGET_ROWS and len(questions) >= TARGET_ROWS,
            "problems": problems,
        }

    def export_summary(self) -> Path:
        """Write ``summary()`` to ``<results_dir>/labels_summary.json`` and return the path."""
        self.results_dir.mkdir(parents=True, exist_ok=True)
        path = self.results_dir / self.SUMMARY_FILE
        path.write_text(
            json.dumps(self.summary(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return path


# ── API adapter ──────────────────────────────────────────────────────────────

DEFAULT_RATER = "osamah"
"""Rater stamped on rows the Labels tab saves without one (PRD section 7)."""

REVIEW_SET = "review_scores"
QUESTION_SET = "rag_questions"


def note_titles(notes_dir: Path) -> list[dict[str, str]]:
    """``{"id", "title"}`` for every citable note, sorted by id. Title is the first ``#`` line."""
    out: list[dict[str, str]] = []
    for stem in sorted(note_ids(notes_dir)):
        lines = (notes_dir / f"{stem}.md").read_text(encoding="utf-8").splitlines()
        title = next((x.lstrip("#").strip() for x in lines if x.startswith("# ")), stem)
        out.append({"id": stem, "title": title})
    return out


def _first(row: Mapping[str, Any], *keys: str) -> Any:
    """The first non-empty value among ``keys``, else ""."""
    return next((row[k] for k in keys if row.get(k) not in (None, "")), "")


def _note_list(value: Any) -> tuple[str, ...]:
    items = value if isinstance(value, list | tuple) else str(value or "").split(NOTE_LIST_SEP)
    return tuple(s for s in (str(x).strip() for x in items) if s)


class LabelsStore:
    """The label store as the API sees it (``ilqs.api.protocols.LabelsStore``).

    Accepts rows in the Labels tab's shape and in the CSV's shape, so the UI and
    a hand-written script both work: ``trade_id`` or ``id`` may stand in for
    ``review_id``, ``id`` for ``question_id``, and ``relevant_notes`` (a list or
    a ``;`` string) for ``relevant_note_ids``. Every save goes through
    ``CsvLabelStore``, so the one-line-diff rules always hold.

    Args:
        settings: Paths for labels, results and the notes corpus.
        rater: Rater recorded when a row does not name one.
    """

    def __init__(self, settings: Settings, rater: str = DEFAULT_RATER) -> None:
        self.store = CsvLabelStore.from_settings(settings)
        self.rater = rater

    def sets(self) -> list[str]:
        """Label set names, sorted."""
        return sorted((QUESTION_SET, REVIEW_SET))

    def _check(self, name: str) -> str:
        if name not in self.sets():
            raise IlqsError(ErrorCode.E_DATA_INVALID, f"unknown label set {name!r}", set=name)
        return name

    def _table(self, name: str) -> CsvTable[Any]:
        return self.store.reviews if self._check(name) == REVIEW_SET else self.store.questions

    def queue(self) -> list[ReviewToScore]:
        """Queued trade reviews waiting for a human score, in queue order."""
        return self.store.queue()

    def read(self, name: str) -> list[dict[str, str]]:
        """CSV rows of one set, sorted by id, each with an extra ``id`` key."""
        return [{"id": r.row_id, **r.to_record()} for r in self._table(name).rows()]

    def to_row(self, name: str, row: Mapping[str, Any]) -> LabelRow:
        """Turn a loose row dict into a validated row. Raises ``IlqsError(E_DATA_INVALID)``."""
        rater = str(_first(row, "rater") or self.rater)
        try:
            if self._check(name) == REVIEW_SET:
                scores = ReviewScores.model_validate({k: row.get(k) for k in SCORE_FIELDS})
                return ReviewScoreRow(
                    review_id=str(_first(row, "review_id", "trade_id", "id")),
                    rater=rater,
                    scores=scores,
                    note=str(row.get("note") or ""),
                )
            return RagQuestionRow(
                question_id=str(_first(row, "question_id", "id")),
                question=str(row.get("question") or ""),
                relevant_note_ids=_note_list(_first(row, "relevant_note_ids", "relevant_notes")),
                rater=rater,
            )
        except ValidationError as e:
            fields = sorted({".".join(str(p) for p in err["loc"]) for err in e.errors()})
            raise IlqsError(
                ErrorCode.E_DATA_INVALID, f"invalid {', '.join(fields)}", set=name
            ) from e

    def save_row(self, name: str, row: Mapping[str, Any]) -> int:
        """Validate and upsert one row; return the set's row count after the save."""
        typed = self.to_row(name, row)
        if isinstance(typed, ReviewScoreRow):
            self.store.save_review(typed)
        elif isinstance(typed, RagQuestionRow):
            self.store.save_question(typed)
        return len(self._table(name).rows())

    def view(self, name: str) -> dict[str, Any]:
        """Everything the Labels tab shows for one set, in the app's ``*Set`` shapes.

        ``review_scores``: ``items`` (queued reviews; ``trade_id`` carries the
        review id the row is saved under), ``rows``, ``rubric``, ``target``.
        ``rag_questions``: ``notes`` (id and title), ``rows``, ``target``.
        """
        if self._check(name) == REVIEW_SET:
            items = [
                {**q.review.model_dump(mode="json"), "trade_id": q.review_id, "trade": q.trade}
                for q in self.store.queue()
            ]
            rows = [
                {"trade_id": r.review_id, **r.scores.model_dump(), "note": r.note}
                for r in self.store.reviews.rows()
            ]
            rubric = [d.model_dump(mode="json") for d in DIMENSIONS]
            return {"items": items, "rows": rows, "rubric": rubric, "target": TARGET_ROWS}
        rows = [
            {
                "id": q.question_id,
                "question": q.question,
                "relevant_notes": list(q.relevant_note_ids),
            }
            for q in self.store.questions.rows()
        ]
        notes = note_titles(self.store.notes_dir)
        return {"notes": notes, "rows": rows, "target": TARGET_ROWS}

    def export(self) -> dict[str, Any]:
        """Write ``results/labels_summary.json``; the app's ``LabelExportResult`` shape."""
        return {"ok": True, "path": str(self.store.export_summary())}
