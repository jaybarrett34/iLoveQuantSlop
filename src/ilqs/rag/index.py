"""Search indexes over chunks: dense cosine and BM25 keyword.

Both implement ``SearchIndex`` (``build``, ``search``, ``save``, ``load``), so the
retriever treats them alike and fusion only sees ranked chunk ids.

Report:
    Retrieval, phase 2 of RAG (M3). Dense top-k cosine is the vector-database
    step; BM25 is the keyword half of hybrid search. FAISS (``IndexFlatIP``) is
    used for the dense search when installed, NumPy otherwise; both are exact,
    so results are identical.
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from pydantic import BaseModel, ConfigDict

from ilqs.rag.chunking import Chunk
from ilqs.rag.embed import Embedder, Matrix

_TOKEN = re.compile(r"\w+")


class Hit(BaseModel):
    """One search result: a chunk id, its score and 1-based rank."""

    model_config = ConfigDict(frozen=True)

    chunk_id: str
    score: float
    rank: int


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens for BM25."""
    return _TOKEN.findall(text.lower())


def _hits(ids: Sequence[str], scores: np.ndarray, k: int) -> list[Hit]:
    """Top-k hits by score, ties broken by corpus order (stable sort)."""
    order = np.argsort(-scores, kind="stable")[:k]
    return [Hit(chunk_id=ids[i], score=float(scores[i]), rank=r + 1) for r, i in enumerate(order)]


class SearchIndex(Protocol):
    """Common shape of the dense and keyword indexes."""

    name: str

    def build(self, chunks: Sequence[Chunk]) -> None:
        """Index ``chunks``."""
        ...

    def search(self, query: str, k: int = 10) -> list[Hit]:
        """Return the top ``k`` chunks for ``query``."""
        ...

    def save(self, folder: Path) -> None:
        """Write the index to ``folder``."""
        ...

    def load(self, folder: Path) -> None:
        """Read an index written by ``save``."""
        ...


class DenseIndex:
    """Exact cosine search over embedded chunks.

    Args:
        embedder: Fitted on the chunk texts during ``build``.
        use_faiss: ``None`` uses FAISS when importable.

    Report:
        The vector store (M3). Cosine similarity of unit vectors, top-k.
    """

    name = "dense"

    def __init__(self, embedder: Embedder, use_faiss: bool | None = None) -> None:
        self.embedder = embedder
        self.use_faiss = (
            importlib.util.find_spec("faiss") is not None if use_faiss is None else use_faiss
        )
        self.ids: list[str] = []
        self.matrix: Matrix = np.zeros((0, 0), dtype=np.float32)
        self._faiss: Any = None

    def _attach_faiss(self) -> None:
        self._faiss = None
        if self.use_faiss and len(self.ids):
            import faiss

            self._faiss = faiss.IndexFlatIP(self.matrix.shape[1])
            self._faiss.add(self.matrix)

    def build(self, chunks: Sequence[Chunk]) -> None:
        """Fit the embedder on the chunks and embed them."""
        texts = [c.embed_text for c in chunks]
        self.ids = [c.id for c in chunks]
        if not texts:
            self.matrix = np.zeros((0, 0), dtype=np.float32)
            self._faiss = None
            return
        self.embedder.fit(texts)
        self.matrix = self.embedder.encode(texts)
        self._attach_faiss()

    def search(self, query: str, k: int = 10) -> list[Hit]:
        """Top-k chunks by cosine similarity to the query embedding."""
        if not self.ids:
            return []
        q = self.embedder.encode([query])
        if self._faiss is not None:
            scores, idx = self._faiss.search(q, min(k, len(self.ids)))
            return [
                Hit(chunk_id=self.ids[i], score=float(s), rank=r + 1)
                for r, (s, i) in enumerate(zip(scores[0], idx[0], strict=True))
            ]
        return _hits(self.ids, self.matrix @ q[0], k)

    def save(self, folder: Path) -> None:
        """Write vectors, ids and the fitted embedder."""
        folder.mkdir(parents=True, exist_ok=True)
        np.save(folder / "dense.npy", self.matrix)
        (folder / "dense_ids.json").write_text(json.dumps(self.ids))
        self.embedder.save(folder / "embedder.bin")

    def load(self, folder: Path) -> None:
        """Read what ``save`` wrote."""
        self.matrix = np.load(folder / "dense.npy")
        self.ids = json.loads((folder / "dense_ids.json").read_text())
        self.embedder.load(folder / "embedder.bin")
        self._attach_faiss()


class BM25Index:
    """Okapi BM25 over lowercase word tokens (``rank_bm25``).

    Report:
        Keyword retrieval, the sparse half of hybrid search (M3, advanced RAG).
        It catches exact terms (tickers, rule names, numbers) that embeddings blur.
    """

    name = "bm25"

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.ids: list[str] = []
        self._tokens: list[list[str]] = []
        self._bm25: Any = None

    def _fit(self) -> None:
        from rank_bm25 import BM25Okapi

        self._bm25 = BM25Okapi(self._tokens, k1=self.k1, b=self.b) if self._tokens else None

    def build(self, chunks: Sequence[Chunk]) -> None:
        """Tokenize and index the chunks."""
        self.ids = [c.id for c in chunks]
        self._tokens = [tokenize(c.embed_text) for c in chunks]
        self._fit()

    def search(self, query: str, k: int = 10) -> list[Hit]:
        """Top-k chunks by BM25 score."""
        if self._bm25 is None:
            return []
        scores = np.asarray(self._bm25.get_scores(tokenize(query)), dtype=np.float64)
        return _hits(self.ids, scores, k)

    def save(self, folder: Path) -> None:
        """Write ids and token lists (BM25 statistics are rebuilt on load)."""
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "bm25.json").write_text(json.dumps({"ids": self.ids, "tokens": self._tokens}))

    def load(self, folder: Path) -> None:
        """Read what ``save`` wrote."""
        data = json.loads((folder / "bm25.json").read_text())
        self.ids, self._tokens = data["ids"], data["tokens"]
        self._fit()
