"""Dense and BM25 indexes over chunks."""

from __future__ import annotations

import itertools
from pathlib import Path

from ilqs.rag.chunking import FixedChunker, chunk_corpus
from ilqs.rag.corpus import Note
from ilqs.rag.embed import TfidfSvdEmbedder
from ilqs.rag.index import BM25Index, DenseIndex


def _dense(notes: list[Note]) -> DenseIndex:
    ix = DenseIndex(TfidfSvdEmbedder(dim=8), use_faiss=False)
    ix.build(chunk_corpus(FixedChunker(), notes))
    return ix


def _bm25(notes: list[Note]) -> BM25Index:
    ix = BM25Index()
    ix.build(chunk_corpus(FixedChunker(), notes))
    return ix


def test_bm25_ranks_the_exact_term_match_first(notes: list[Note]) -> None:
    hits = _bm25(notes).search("MYM gap continuation", k=3)
    assert hits[0].chunk_id == "03-fvg#0"
    assert [h.rank for h in hits] == [1, 2, 3]
    assert hits[0].score > hits[1].score


def test_dense_ranks_the_topical_note_first(notes: list[Note]) -> None:
    hits = _dense(notes).search("trailing drawdown daily loss limit", k=5)
    assert hits[0].chunk_id == "01-topstep#0"
    assert all(a.score >= b.score for a, b in itertools.pairwise(hits))


def test_k_caps_the_number_of_hits(notes: list[Note]) -> None:
    assert len(_dense(notes).search("price", k=2)) == 2
    assert len(_bm25(notes).search("price", k=2)) == 2


def test_empty_indexes_return_no_hits() -> None:
    dense, bm25 = DenseIndex(TfidfSvdEmbedder(), use_faiss=False), BM25Index()
    dense.build([])
    bm25.build([])
    assert dense.search("anything") == []
    assert bm25.search("anything") == []


def test_save_load_round_trip_gives_identical_results(notes: list[Note], tmp_path: Path) -> None:
    dense, bm25 = _dense(notes), _bm25(notes)
    dense.save(tmp_path)
    bm25.save(tmp_path)
    dense2, bm252 = DenseIndex(TfidfSvdEmbedder(), use_faiss=False), BM25Index()
    dense2.load(tmp_path)
    bm252.load(tmp_path)
    q = "stop loss at the broker"
    assert [h.chunk_id for h in dense2.search(q)] == [h.chunk_id for h in dense.search(q)]
    assert [h.chunk_id for h in bm252.search(q)] == [h.chunk_id for h in bm25.search(q)]
