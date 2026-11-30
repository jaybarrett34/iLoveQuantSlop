"""Fixtures for tests/rag. The tiny corpus and providers live in ``rag_fakes``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from rag_fakes import NOTES, tiny_notes

from ilqs.rag.chunking import RecursiveChunker
from ilqs.rag.corpus import Note
from ilqs.rag.embed import TfidfSvdEmbedder
from ilqs.rag.retriever import Retriever


@pytest.fixture
def notes() -> list[Note]:
    return tiny_notes()


@pytest.fixture
def notes_dir(tmp_path: Path) -> Path:
    """The tiny corpus written as markdown files in a temp folder."""
    d = tmp_path / "notes"
    d.mkdir()
    for note_id, text in NOTES.items():
        (d / f"{note_id}.md").write_text(text)
    return d


@pytest.fixture
def build_retriever(notes: list[Note]) -> Callable[..., Retriever]:
    """``build_retriever(**kwargs)``: tiny-corpus retriever with the TF-IDF/SVD embedder."""

    def make(**kwargs: object) -> Retriever:
        return Retriever.build(
            notes, RecursiveChunker(max_tokens=60, min_tokens=5), TfidfSvdEmbedder(), **kwargs
        )

    return make
