"""The retrieval pipeline: chunk, index, search, fuse, re-rank, persist.

``Retriever.from_settings(settings)`` loads the corpus from ``settings.notes_dir``
and caches the built indexes under ``settings.cache_dir / "rag" / <fingerprint>``.
The fingerprint covers the note texts, the chunker and the embedder, so editing
a note or switching embedder rebuilds instead of serving a stale index.

Report:
    The full RAG retrieval path (M3): ingestion, chunking, dense and keyword
    search, reciprocal rank fusion, optional query rewriting and cross-encoder
    re-ranking. ``mode`` and the flags are the knobs of the retrieval ablation
    (dense vs hybrid vs hybrid plus re-rank) scored by ``ilqs.rag.metrics``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ilqs.core.logging import get_logger
from ilqs.core.settings import Settings
from ilqs.rag.chunking import Chunk, Chunker, RecursiveChunker, chunk_corpus
from ilqs.rag.corpus import Note, load_corpus
from ilqs.rag.embed import Embedder, default_embedder
from ilqs.rag.fusion import reciprocal_rank_fusion
from ilqs.rag.index import BM25Index, DenseIndex, Hit
from ilqs.rag.query import QueryRewriter
from ilqs.rag.rerank import NoOpReranker, Reranker

Mode = Literal["dense", "bm25", "hybrid"]
_log = get_logger("rag.retriever")


class RetrievedChunk(BaseModel):
    """A chunk with its retrieval score (fused when more than one ranking was merged)."""

    model_config = ConfigDict(frozen=True)

    chunk: Chunk
    score: float
    rank: int


class NoteHit(BaseModel):
    """A note ranked by its best chunk."""

    model_config = ConfigDict(frozen=True)

    note_id: str
    title: str
    score: float
    rank: int
    chunk_id: str
    snippet: str


def fingerprint(notes: Sequence[Note], chunker: Chunker, embedder: Embedder) -> str:
    """Stable hash of everything an index depends on."""
    h = hashlib.sha256()
    h.update(
        json.dumps(
            [chunker.name, sorted(vars(chunker).items()), embedder.name], default=str
        ).encode()
    )
    for n in notes:
        h.update(n.id.encode())
        h.update(hashlib.sha256(n.text.encode()).digest())
    return h.hexdigest()[:16]


class Retriever:
    """Hybrid dense plus BM25 retriever over one chunking of the corpus.

    Args:
        chunks: The indexed chunks.
        dense: A built ``DenseIndex`` over ``chunks``.
        bm25: A built ``BM25Index`` over ``chunks``.
        reranker: Applied to the top ``rerank_depth`` fused candidates.
        rewriter: Optional multi-query rewriter.
        rrf_k: Reciprocal rank fusion constant.
        depth: How many hits each index contributes before fusion.
        rerank_depth: How many fused candidates the re-ranker sees.

    Report:
        The retriever behind ``search_notes`` and cited answers (M3).
    """

    def __init__(
        self,
        chunks: Sequence[Chunk],
        dense: DenseIndex,
        bm25: BM25Index,
        reranker: Reranker | None = None,
        rewriter: QueryRewriter | None = None,
        rrf_k: int = 60,
        depth: int = 30,
        rerank_depth: int = 20,
    ) -> None:
        self.chunks = {c.id: c for c in chunks}
        self.dense = dense
        self.bm25 = bm25
        self.reranker: Reranker = reranker or NoOpReranker()
        self.rewriter = rewriter
        self.rrf_k = rrf_k
        self.depth = depth
        self.rerank_depth = rerank_depth

    # ── construction ────────────────────────────────────────────────────────

    @classmethod
    def build(
        cls,
        notes: Sequence[Note],
        chunker: Chunker | None = None,
        embedder: Embedder | None = None,
        **kwargs: object,
    ) -> Retriever:
        """Chunk ``notes`` and build both indexes in memory."""
        chunks = chunk_corpus(chunker or RecursiveChunker(), notes)
        dense = DenseIndex(embedder or default_embedder())
        dense.build(chunks)
        bm25 = BM25Index()
        bm25.build(chunks)
        return cls(chunks, dense, bm25, **kwargs)  # type: ignore[arg-type]

    def save(self, folder: Path) -> None:
        """Persist chunks and both indexes to ``folder``."""
        folder.mkdir(parents=True, exist_ok=True)
        rows = [c.model_dump_json() for c in self.chunks.values()]
        (folder / "chunks.jsonl").write_text("\n".join(rows) + "\n")
        self.dense.save(folder)
        self.bm25.save(folder)

    @classmethod
    def load(cls, folder: Path, embedder: Embedder, **kwargs: object) -> Retriever:
        """Load a retriever written by ``save``; ``embedder`` must be the same kind."""
        lines = (folder / "chunks.jsonl").read_text().splitlines()
        chunks = [Chunk.model_validate_json(ln) for ln in lines if ln.strip()]
        dense = DenseIndex(embedder)
        dense.load(folder)
        bm25 = BM25Index()
        bm25.load(folder)
        return cls(chunks, dense, bm25, **kwargs)  # type: ignore[arg-type]

    @classmethod
    def from_notes_dir(
        cls,
        notes_dir: Path,
        cache_dir: Path | None,
        chunker: Chunker | None = None,
        embedder: Embedder | None = None,
        **kwargs: object,
    ) -> Retriever:
        """Load notes and reuse a cached index when its fingerprint matches.

        Args:
            notes_dir: Folder of markdown notes.
            cache_dir: Root cache folder; indexes go to ``cache_dir/rag/<fp>``.
                ``None`` builds in memory only.
            chunker: Defaults to ``RecursiveChunker()``.
            embedder: Defaults to ``default_embedder()``.
            **kwargs: Passed to the ``Retriever`` constructor.
        """
        notes = load_corpus(notes_dir)
        chunker = chunker or RecursiveChunker()
        embedder = embedder or default_embedder()
        if cache_dir is None:
            return cls.build(notes, chunker, embedder, **kwargs)
        folder = cache_dir / "rag" / fingerprint(notes, chunker, embedder)
        if (folder / "chunks.jsonl").exists():
            try:
                return cls.load(folder, embedder, **kwargs)
            except (OSError, ValueError, KeyError) as e:
                _log.warning("rag cache unreadable, rebuilding", folder=str(folder), error=str(e))
        retriever = cls.build(notes, chunker, embedder, **kwargs)
        retriever.save(folder)
        return retriever

    @classmethod
    def from_settings(cls, settings: Settings, **kwargs: object) -> Retriever:
        """``from_notes_dir(settings.notes_dir, settings.cache_dir, ...)``."""
        return cls.from_notes_dir(settings.notes_dir, settings.cache_dir, **kwargs)  # type: ignore[arg-type]

    # ── search ──────────────────────────────────────────────────────────────

    def chunk(self, chunk_id: str) -> Chunk:
        """Look up a chunk by id."""
        return self.chunks[chunk_id]

    def _rankings(self, queries: Sequence[str], mode: Mode) -> list[list[Hit]]:
        indexes = {"dense": [self.dense], "bm25": [self.bm25], "hybrid": [self.dense, self.bm25]}[
            mode
        ]
        return [ix.search(q, self.depth) for q in queries for ix in indexes]

    def retrieve(
        self,
        question: str,
        k: int = 5,
        mode: Mode = "hybrid",
        rerank: bool = True,
        rewrite: bool | None = None,
    ) -> list[RetrievedChunk]:
        """Top ``k`` chunks for ``question``.

        Args:
            question: Natural-language question.
            k: Number of chunks to return.
            mode: ``dense``, ``bm25`` or ``hybrid`` (both, fused).
            rerank: Apply the configured re-ranker to the fused candidates.
            rewrite: Use the query rewriter; ``None`` means "if one is configured".

        Returns:
            Chunks best first. With a single ranking the score is the index's own
            score; otherwise it is the fused RRF score.
        """
        use_rewrite = self.rewriter is not None if rewrite is None else rewrite
        queries = self.rewriter.rewrite(question) if (use_rewrite and self.rewriter) else [question]
        rankings = self._rankings(queries, mode)
        if len(rankings) == 1:
            scored = [(h.chunk_id, h.score) for h in rankings[0]]
        else:
            scored = reciprocal_rank_fusion(
                [[h.chunk_id for h in r] for r in rankings], k=self.rrf_k
            )
        if rerank and not isinstance(self.reranker, NoOpReranker):
            head = scored[: self.rerank_depth]
            score_of = dict(head)
            order = self.reranker.rerank(
                question, [(cid, self.chunks[cid].text) for cid, _ in head]
            )
            scored = [(cid, score_of[cid]) for cid in order] + scored[self.rerank_depth :]
        return [
            RetrievedChunk(chunk=self.chunks[cid], score=s, rank=i + 1)
            for i, (cid, s) in enumerate(scored[:k])
        ]

    def search_notes(self, question: str, k: int = 5, **kwargs: object) -> list[NoteHit]:
        """Top ``k`` distinct notes, each ranked by its best chunk.

        Extra keyword arguments go to ``retrieve`` (``mode``, ``rerank``, ``rewrite``).
        """
        chunks = self.retrieve(question, k=max(k * 6, self.depth), **kwargs)  # type: ignore[arg-type]
        out: list[NoteHit] = []
        seen: set[str] = set()
        for rc in chunks:
            c = rc.chunk
            if c.note_id in seen:
                continue
            seen.add(c.note_id)
            out.append(
                NoteHit(
                    note_id=c.note_id,
                    title=c.title,
                    score=rc.score,
                    rank=len(out) + 1,
                    chunk_id=c.id,
                    snippet=c.text[:300],
                )
            )
            if len(out) == k:
                break
        return out
