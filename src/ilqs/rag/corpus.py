"""Load the research-note corpus from ``corpus/notes/*.md``.

Report:
    Ingestion, phase 1 of RAG (M3). Each markdown note becomes one ``Note``
    whose id is its filename stem (``82-the-15m-lean``) and whose title is its
    first heading. Note ids are what the labeled research questions point at,
    so retrieval metrics are scored at the note level.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")


class Note(BaseModel):
    """One research note.

    Attributes:
        id: Filename stem, unique within the corpus.
        title: Text of the first markdown heading, or the id when there is none.
        text: Full markdown body.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    text: str


def first_heading(text: str) -> str | None:
    """Return the text of the first markdown heading outside code fences, if any."""
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and (m := _HEADING.match(line)):
            return m.group(1).strip()
    return None


def load_note(path: Path) -> Note:
    """Read one markdown file into a ``Note``."""
    text = path.read_text(encoding="utf-8")
    return Note(id=path.stem, title=first_heading(text) or path.stem, text=text)


def load_corpus(notes_dir: Path, pattern: str = "*.md") -> list[Note]:
    """Load every note in ``notes_dir``, sorted by id so order is stable.

    Args:
        notes_dir: Folder of markdown notes.
        pattern: Glob for note files.

    Returns:
        Notes sorted by id. Empty files are skipped.

    Raises:
        FileNotFoundError: If ``notes_dir`` does not exist.
    """
    if not notes_dir.is_dir():
        raise FileNotFoundError(f"notes folder not found: {notes_dir}")
    notes = [load_note(p) for p in sorted(notes_dir.glob(pattern))]
    return [n for n in notes if n.text.strip()]
