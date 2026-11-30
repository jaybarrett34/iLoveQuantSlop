"""Fixed and recursive chunkers."""

from __future__ import annotations

import pytest

from ilqs.rag.chunking import FixedChunker, RecursiveChunker, estimate_tokens
from ilqs.rag.corpus import Note


def _words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_fixed_chunker_windows_overlap_by_the_configured_amount() -> None:
    note = Note(id="n", title="n", text=_words(1200))
    chunks = FixedChunker(size=500, overlap=50).split(note)
    # starts at 0, 450, 900: the third window reaches the end (word 1199)
    assert len(chunks) == 3
    first, second = chunks[0].text.split(), chunks[1].text.split()
    assert len(first) == 500
    assert first[-50:] == second[:50]
    assert chunks[-1].text.split()[-1] == "w1199"


def test_fixed_chunker_short_note_is_one_chunk_with_numbered_id() -> None:
    chunks = FixedChunker().split(Note(id="tiny", title="t", text="a b c"))
    assert [c.id for c in chunks] == ["tiny#0"]


def test_fixed_chunker_rejects_overlap_not_below_size() -> None:
    with pytest.raises(ValueError, match="overlap"):
        FixedChunker(size=50, overlap=50)


def test_recursive_chunker_splits_at_headings() -> None:
    text = "\n\n".join(f"## Part {i}\n\n{_words(30, f'p{i}x')}" for i in range(3))
    chunks = RecursiveChunker(max_tokens=100, min_tokens=5).split(
        Note(id="n", title="T", text=text)
    )
    assert [c.heading for c in chunks] == ["Part 0", "Part 1", "Part 2"]
    assert all(c.text.split()[-1].startswith(f"p{i}x") for i, c in enumerate(chunks))


def test_recursive_chunker_respects_the_budget_and_keeps_every_word() -> None:
    paragraphs = [f"{_words(25, f'q{i}w')}." for i in range(8)]
    text = "# Long\n\n" + "\n\n".join(paragraphs)
    chunks = RecursiveChunker(max_tokens=60, min_tokens=5).split(Note(id="n", title="T", text=text))
    assert len(chunks) > 1
    assert all(estimate_tokens(c.text) <= 60 for c in chunks)
    joined = " ".join(c.text for c in chunks).split()
    assert joined == text.split()


def test_recursive_chunker_does_not_split_on_a_heading_inside_code() -> None:
    body = _words(20)
    text = f"# Top\n\n{body}\n\n```\n# comment in code\nx = 1\n```\n\n{body}"
    chunks = RecursiveChunker(max_tokens=200, min_tokens=5).split(
        Note(id="n", title="T", text=text)
    )
    assert len(chunks) == 1
    assert "# comment in code" in chunks[0].text


def test_recursive_chunker_merges_a_short_section_into_the_next() -> None:
    text = f"# Intro\n\nshort.\n\n## Body\n\n{_words(30)}"
    chunks = RecursiveChunker(max_tokens=100, min_tokens=10).split(
        Note(id="n", title="T", text=text)
    )
    assert len(chunks) == 1
    assert chunks[0].heading == "Intro"
    assert "short." in chunks[0].text


def test_embed_text_prefixes_title_and_heading() -> None:
    text = f"# T\n\n{_words(5)}\n\n## Sub\n\n{_words(12)}"
    chunks = RecursiveChunker(max_tokens=100, min_tokens=3).split(
        Note(id="n", title="T", text=text)
    )
    assert chunks[-1].embed_text.splitlines()[:2] == ["T", "Sub"]
