"""Split notes into retrievable chunks.

Two strategies, so the retrieval ablation can compare them:

- ``FixedChunker``: windows of about 500 tokens with 50 tokens of overlap.
- ``RecursiveChunker``: split on headings first, then paragraphs, then
  sentences, packing pieces up to the token budget. Fenced code blocks are
  never split in the middle of a heading scan.

Token counts are a whitespace estimate (one token per word). That is cheap,
deterministic, and close enough for sizing chunks.

Report:
    Chunking, phase 1 of RAG (M3). Fixed windows are the baseline; recursive
    splitting keeps a note's sections intact so a retrieved chunk reads as one
    idea. Chunk ids (``<note_id>#<n>``) are what answers cite.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from ilqs.rag.corpus import Note

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")


class Chunk(BaseModel):
    """A retrievable piece of one note.

    Attributes:
        id: ``<note_id>#<index>``, unique within one chunking of the corpus.
        note_id: Id of the source note.
        title: Title of the source note.
        heading: Nearest heading above the chunk ("" when none).
        text: The chunk body.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    note_id: str
    title: str
    heading: str = ""
    text: str

    @property
    def embed_text(self) -> str:
        """Text used for indexing: title and heading give short chunks their context."""
        parts = [self.title] + (
            [self.heading] if self.heading and self.heading != self.title else []
        )
        return "\n".join([*parts, self.text])


def estimate_tokens(text: str) -> int:
    """Whitespace token estimate: one token per word."""
    return len(text.split())


class Chunker(Protocol):
    """Anything that turns a note into chunks."""

    name: str

    def split(self, note: Note) -> list[Chunk]:
        """Chunk one note."""
        ...


def chunk_corpus(chunker: Chunker, notes: Iterable[Note]) -> list[Chunk]:
    """Apply ``chunker`` to every note, preserving note order."""
    return [c for n in notes for c in chunker.split(n)]


def _make_chunks(note: Note, pieces: Sequence[tuple[str, str]]) -> list[Chunk]:
    """Turn (heading, text) pieces into numbered chunks, dropping blank ones."""
    kept = [(h, t.strip()) for h, t in pieces if t.strip()]
    return [
        Chunk(id=f"{note.id}#{i}", note_id=note.id, title=note.title, heading=h, text=t)
        for i, (h, t) in enumerate(kept)
    ]


def _word_windows(words: Sequence[str], size: int, overlap: int) -> list[str]:
    """Join ``words`` into windows of ``size`` advancing by ``size - overlap``."""
    if not words:
        return []
    step = max(1, size - overlap)
    out: list[str] = []
    for start in range(0, len(words), step):
        out.append(" ".join(words[start : start + size]))
        if start + size >= len(words):
            break
    return out


class FixedChunker:
    """Fixed windows of about ``size`` tokens with ``overlap`` tokens shared.

    Report:
        The baseline chunker in the retrieval ablation (M3, fixed-size chunking).
    """

    name = "fixed"

    def __init__(self, size: int = 500, overlap: int = 50) -> None:
        if not 0 <= overlap < size:
            raise ValueError("need 0 <= overlap < size")
        self.size = size
        self.overlap = overlap

    def split(self, note: Note) -> list[Chunk]:
        """Chunk one note into overlapping word windows."""
        windows = _word_windows(note.text.split(), self.size, self.overlap)
        return _make_chunks(note, [("", w) for w in windows])


def _sections(text: str) -> list[tuple[str, str]]:
    """Split markdown into (heading, body) sections at headings outside code fences."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else _HEADING.match(line)
        if m:
            sections.append((m.group(1).strip(), [line]))
        else:
            sections[-1][1].append(line)
    return [(h, "\n".join(lines)) for h, lines in sections if "\n".join(lines).strip()]


def _paragraphs(text: str) -> list[str]:
    """Split on blank lines, keeping fenced code blocks whole."""
    out: list[str] = []
    cur: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and not line.strip():
            if cur:
                out.append("\n".join(cur))
                cur = []
        else:
            cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return out


def _sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(text) if s.strip()]


def _pack(pieces: Sequence[str], max_tokens: int, sep: str) -> list[str]:
    """Greedily join consecutive pieces while the total stays within ``max_tokens``."""
    out: list[str] = []
    cur: list[str] = []
    size = 0
    for p in pieces:
        n = estimate_tokens(p)
        if cur and size + n > max_tokens:
            out.append(sep.join(cur))
            cur, size = [], 0
        cur.append(p)
        size += n
    if cur:
        out.append(sep.join(cur))
    return out


class RecursiveChunker:
    """Headings, then paragraphs, then sentences, packed up to ``max_tokens``.

    Sections shorter than ``min_tokens`` are merged into the next section so a
    lone heading never becomes its own chunk.

    Report:
        The structure-aware chunker in the retrieval ablation (M3, recursive
        chunking). It follows the note's own headings, so each chunk tends to
        hold one sub-finding.
    """

    name = "recursive"

    def __init__(self, max_tokens: int = 500, min_tokens: int = 40) -> None:
        if max_tokens < 1 or min_tokens < 0:
            raise ValueError("max_tokens must be positive and min_tokens non-negative")
        self.max_tokens = max_tokens
        self.min_tokens = min_tokens

    def _split_text(self, text: str) -> list[str]:
        """Split one section body down to pieces that fit the budget."""
        if estimate_tokens(text) <= self.max_tokens:
            return [text]
        pieces: list[str] = []
        for para in _paragraphs(text):
            if estimate_tokens(para) <= self.max_tokens:
                pieces.append(para)
                continue
            for sent in _sentences(para):
                if estimate_tokens(sent) <= self.max_tokens:
                    pieces.append(sent)
                else:
                    pieces.extend(_word_windows(sent.split(), self.max_tokens, 0))
        return _pack(pieces, self.max_tokens, "\n\n")

    def _merged_sections(self, text: str) -> list[tuple[str, str]]:
        merged: list[tuple[str, str]] = []
        pending: tuple[str, str] | None = None
        for heading, body in _sections(text):
            if pending is not None:
                heading, body = pending[0] or heading, pending[1] + "\n\n" + body
                pending = None
            if estimate_tokens(body) < self.min_tokens:
                pending = (heading, body)
            else:
                merged.append((heading, body))
        if pending is not None:
            if (
                merged
                and estimate_tokens(merged[-1][1]) + estimate_tokens(pending[1]) <= self.max_tokens
            ):
                merged[-1] = (merged[-1][0], merged[-1][1] + "\n\n" + pending[1])
            else:
                merged.append(pending)
        return merged

    def split(self, note: Note) -> list[Chunk]:
        """Chunk one note along its structure."""
        pieces = [
            (h, t) for h, body in self._merged_sections(note.text) for t in self._split_text(body)
        ]
        return _make_chunks(note, pieces)
