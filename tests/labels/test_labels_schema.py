"""File-level validation of the label CSVs: values, ids, order, endings, note ids."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from ilqs.labels.schema import RagQuestionRow, ReviewScoreRow, note_ids, validate_file

REVIEW_HEADER = (
    "review_id,rater,setup_read,execution,rule_adherence,lesson_quality,overall,note,saved_at\n"
)
QUESTION_HEADER = "question_id,question,relevant_note_ids,rater,saved_at\n"
GOOD_REVIEW = "r001,osamah,4,3,5,2,3,fine,2026-12-01T18:30:00+00:00\n"
GOOD_QUESTION = "q001,Does the 15 minute lean hold up?,82-the-15m-lean,osamah,\n"
WriteCsv = Callable[[str], Path]


def test_header_only_review_file_is_valid(write_csv: WriteCsv) -> None:
    assert validate_file(ReviewScoreRow, write_csv(REVIEW_HEADER)) == []


def test_good_rows_are_valid(write_csv: WriteCsv, notes_dir: Path) -> None:
    assert validate_file(ReviewScoreRow, write_csv(REVIEW_HEADER + GOOD_REVIEW)) == []
    path = write_csv(QUESTION_HEADER + GOOD_QUESTION)
    assert validate_file(RagQuestionRow, path, note_ids(notes_dir)) == []


@pytest.mark.parametrize("cell", ["0", "6", "4.5", "", "x"])
def test_score_that_is_not_a_whole_number_from_1_to_5_is_rejected(
    write_csv: WriteCsv, cell: str
) -> None:
    row = GOOD_REVIEW.replace("osamah,4,", f"osamah,{cell},")
    problems = validate_file(ReviewScoreRow, write_csv(REVIEW_HEADER + row))
    assert problems == ["line 2: invalid value in setup_read"]


def test_rater_must_be_a_lowercase_name(write_csv: WriteCsv) -> None:
    row = GOOD_REVIEW.replace("osamah", "Osamah B")
    assert validate_file(ReviewScoreRow, write_csv(REVIEW_HEADER + row)) == [
        "line 2: invalid value in rater"
    ]


def test_duplicate_ids_are_reported(write_csv: WriteCsv) -> None:
    problems = validate_file(ReviewScoreRow, write_csv(REVIEW_HEADER + GOOD_REVIEW * 2))
    assert problems == ["duplicate ids ['r001']"]


def test_unsorted_rows_are_reported(write_csv: WriteCsv) -> None:
    text = REVIEW_HEADER + GOOD_REVIEW.replace("r001", "r002") + GOOD_REVIEW
    assert validate_file(ReviewScoreRow, write_csv(text)) == ["rows are not sorted by id"]


def test_wrong_header_is_reported(write_csv: WriteCsv) -> None:
    text = REVIEW_HEADER.replace("overall,", "")
    assert validate_file(ReviewScoreRow, write_csv(text))[0].startswith("header is")


def test_crlf_line_endings_are_reported(write_csv: WriteCsv) -> None:
    text = (REVIEW_HEADER + GOOD_REVIEW).replace("\n", "\r\n")
    assert validate_file(ReviewScoreRow, write_csv(text)) == [
        "file has CRLF line endings, expected LF"
    ]


def test_unknown_note_id_is_reported(write_csv: WriteCsv, notes_dir: Path) -> None:
    row = GOOD_QUESTION.replace("82-the-15m-lean", "82-the-15m-lean;99-not-a-note")
    problems = validate_file(RagQuestionRow, write_csv(QUESTION_HEADER + row), note_ids(notes_dir))
    assert problems == ["line 2: unknown note ids ['99-not-a-note']"]


def test_question_without_notes_is_rejected(write_csv: WriteCsv) -> None:
    row = GOOD_QUESTION.replace("82-the-15m-lean", "")
    assert validate_file(RagQuestionRow, write_csv(QUESTION_HEADER + row)) == [
        "line 2: invalid value in relevant_note_ids"
    ]


def test_repeated_note_in_one_question_is_rejected(write_csv: WriteCsv) -> None:
    row = GOOD_QUESTION.replace("82-the-15m-lean", "82-the-15m-lean;82-the-15m-lean")
    assert validate_file(RagQuestionRow, write_csv(QUESTION_HEADER + row)) == [
        "line 2: invalid value in relevant_note_ids"
    ]


def test_note_ids_are_file_stems_without_readme(notes_dir: Path) -> None:
    assert note_ids(notes_dir) == {
        "01-evidence-base",
        "82-the-15m-lean",
        "88-the-cost-was-too-high",
    }


def test_missing_file_is_a_problem_not_a_crash(tmp_path: Path) -> None:
    assert validate_file(ReviewScoreRow, tmp_path / "nope.csv") == ["nope.csv does not exist"]
