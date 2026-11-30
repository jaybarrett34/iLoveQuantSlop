"""Loading notes from a folder."""

from __future__ import annotations

from pathlib import Path

import pytest

from ilqs.rag.corpus import first_heading, load_corpus


def test_load_corpus_reads_every_note_sorted_with_titles(notes_dir: Path) -> None:
    notes = load_corpus(notes_dir)
    assert [n.id for n in notes] == sorted(n.id for n in notes)
    assert len(notes) == 5
    assert notes[0].title == "Topstep rules"


def test_empty_files_are_skipped(notes_dir: Path) -> None:
    (notes_dir / "00-blank.md").write_text("  \n")
    assert "00-blank" not in {n.id for n in load_corpus(notes_dir)}


def test_note_without_heading_uses_its_id_as_title(notes_dir: Path) -> None:
    (notes_dir / "99-plain.md").write_text("Just text.\n")
    plain = next(n for n in load_corpus(notes_dir) if n.id == "99-plain")
    assert plain.title == "99-plain"


def test_heading_inside_code_fence_is_not_the_title() -> None:
    text = "```\n# not a title\n```\n\n## Real title\nbody"
    assert first_heading(text) == "Real title"


def test_missing_folder_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_corpus(tmp_path / "nope")
