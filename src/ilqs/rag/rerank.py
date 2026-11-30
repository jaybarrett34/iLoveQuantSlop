"""Optional cross-encoder re-ranking with a no-op fallback.

Report:
    Re-ranking (M3, advanced RAG). A cross-encoder reads the question and each
    candidate chunk together and re-scores them, which is slower but more
    precise than the bi-encoder. Used only when sentence-transformers is
    installed; otherwise the fused order is kept unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

from ilqs.rag.embed import sentence_transformers_available


class Reranker(Protocol):
    """Reorders candidate (chunk_id, text) pairs for a query."""

    name: str

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[str]:
        """Return the candidate ids, best first."""
        ...


class NoOpReranker:
    """Keeps the incoming order."""

    name = "none"

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[str]:
        """Return ids in their original order."""
        return [cid for cid, _ in candidates]


class CrossEncoderReranker:
    """sentence-transformers ``CrossEncoder`` (MS MARCO MiniLM by default), loaded lazily."""

    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2") -> None:
        self.model_name = model_name
        self.name = f"ce-{model_name.rsplit('/', 1)[-1]}"
        self._model: Any = None

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[str]:
        """Score every (query, text) pair and sort by score, stable on ties."""
        if not candidates:
            return []
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        scores = self._model.predict([(query, text) for _, text in candidates])
        order = sorted(range(len(candidates)), key=lambda i: -float(scores[i]))
        return [candidates[i][0] for i in order]


def default_reranker(enabled: bool = True) -> Reranker:
    """A cross-encoder when enabled and importable, else the no-op."""
    if enabled and sentence_transformers_available():
        return CrossEncoderReranker()
    return NoOpReranker()
