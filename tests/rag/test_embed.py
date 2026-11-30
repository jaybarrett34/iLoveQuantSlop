"""TF-IDF plus SVD fallback embedder and embedder selection."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import ilqs.rag.embed as embed
from ilqs.rag.embed import SentenceTransformerEmbedder, TfidfSvdEmbedder, default_embedder

DOCS = [
    "daily loss limit and trailing drawdown in the combine",
    "volume weighted average price trend in the morning",
    "fair value gap continuation on micro futures",
    "overnight globex range and the regular session",
    "stop loss and take profit bracket at the broker",
]


def _fitted(docs: list[str] = DOCS) -> TfidfSvdEmbedder:
    e = TfidfSvdEmbedder(dim=8)
    e.fit(docs)
    return e


def test_rows_are_unit_length() -> None:
    m = _fitted().encode(DOCS)
    assert m.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(m, axis=1), 1.0, atol=1e-5)


def test_query_is_closest_to_the_document_sharing_its_terms() -> None:
    e = _fitted()
    sims = e.encode(DOCS) @ e.encode(["what is the daily loss limit"])[0]
    assert int(np.argmax(sims)) == 0


def test_encode_before_fit_raises() -> None:
    with pytest.raises(RuntimeError, match="before fit"):
        TfidfSvdEmbedder().encode(["x"])


def test_two_document_corpus_falls_back_to_plain_tfidf() -> None:
    e = _fitted(DOCS[:2])
    m = e.encode(DOCS[:2])
    assert m.shape[0] == 2
    np.testing.assert_allclose(np.linalg.norm(m, axis=1), 1.0, atol=1e-5)


def test_save_and_load_reproduce_the_same_vectors(tmp_path: Path) -> None:
    e = _fitted()
    e.save(tmp_path / "emb.bin")
    fresh = TfidfSvdEmbedder()
    fresh.load(tmp_path / "emb.bin")
    np.testing.assert_allclose(fresh.encode(DOCS), e.encode(DOCS), atol=1e-6)


def test_auto_picks_tfidf_when_sentence_transformers_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(embed, "sentence_transformers_available", lambda: False)
    assert isinstance(default_embedder(), TfidfSvdEmbedder)


def test_auto_picks_sentence_transformers_when_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embed, "sentence_transformers_available", lambda: True)
    assert isinstance(default_embedder(), SentenceTransformerEmbedder)  # lazy: no download


def test_unknown_preference_raises() -> None:
    with pytest.raises(ValueError, match="unknown"):
        default_embedder("word2vec")
