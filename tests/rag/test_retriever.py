"""The retrieval pipeline: modes, fusion, rerank, rewrite, caching, and the real corpus."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from rag_fakes import ScriptProvider

import ilqs.rag.rerank as rerank
from ilqs.core.settings import Settings
from ilqs.rag.chunking import FixedChunker, RecursiveChunker, chunk_corpus, estimate_tokens
from ilqs.rag.corpus import load_corpus
from ilqs.rag.embed import TfidfSvdEmbedder
from ilqs.rag.metrics import LabeledQuestion, evaluate
from ilqs.rag.query import QueryRewriter
from ilqs.rag.rerank import NoOpReranker, default_reranker
from ilqs.rag.retriever import Retriever

Build = Callable[..., Retriever]


class ReverseReranker:
    """A reranker with the same interface that inverts the candidate order."""

    name = "reverse"

    def __init__(self) -> None:
        self.seen: list[list[str]] = []

    def rerank(self, query: str, candidates: Sequence[tuple[str, str]]) -> list[str]:
        ids = [cid for cid, _ in candidates]
        self.seen.append(ids)
        return ids[::-1]


@pytest.mark.parametrize("mode", ["dense", "bm25", "hybrid"])
def test_every_mode_finds_the_topstep_note(build_retriever: Build, mode: str) -> None:
    hits = build_retriever().search_notes("daily loss limit and trailing drawdown", k=3, mode=mode)
    assert hits[0].note_id == "01-topstep"


def test_search_notes_returns_distinct_notes_ranked_from_one(build_retriever: Build) -> None:
    hits = build_retriever().search_notes("session", k=5)
    ids = [h.note_id for h in hits]
    assert len(ids) == len(set(ids)) == 5
    assert [h.rank for h in hits] == [1, 2, 3, 4, 5]
    assert all(h.chunk_id.startswith(f"{h.note_id}#") for h in hits)


def test_reranker_reorders_only_the_fused_head(build_retriever: Build) -> None:
    rr = ReverseReranker()
    retriever = build_retriever(reranker=rr, rerank_depth=3)
    plain = [c.chunk.id for c in retriever.retrieve("stop loss bracket", k=6, rerank=False)]
    reranked = [c.chunk.id for c in retriever.retrieve("stop loss bracket", k=6)]
    assert rr.seen == [plain[:3]]
    assert reranked == plain[:3][::-1] + plain[3:]


def test_default_reranker_is_noop_without_sentence_transformers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rerank, "sentence_transformers_available", lambda: False)
    assert isinstance(default_reranker(), NoOpReranker)


def test_rewrites_are_retrieved_and_fused(build_retriever: Build) -> None:
    reply = json.dumps({"queries": ["fair value gap MES MYM"]})
    rewriter = QueryRewriter(ScriptProvider(lambda _: reply), n=1)
    retriever = build_retriever(rewriter=rewriter)
    question = "does that three candle thing work elsewhere?"
    assert retriever.search_notes(question, k=1, rewrite=False)[0].note_id != "03-fvg"
    assert retriever.search_notes(question, k=1)[0].note_id == "03-fvg"


def test_index_is_cached_and_rebuilt_when_a_note_changes(notes_dir: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"

    def make() -> Retriever:
        return Retriever.from_notes_dir(notes_dir, cache, embedder=TfidfSvdEmbedder())

    first = make()
    folders = list((cache / "rag").iterdir())
    assert len(folders) == 1
    q = "overnight range"
    assert [c.chunk.id for c in make().retrieve(q)] == [c.chunk.id for c in first.retrieve(q)]
    (notes_dir / "02-vwap.md").write_text("# VWAP trend\n\nEdited note about anchored VWAP.")
    make()
    assert len(list((cache / "rag").iterdir())) == 2


# ── real corpus ─────────────────────────────────────────────────────────────

#: Hand-labeled from reading the notes; wording avoids copying the titles.
REAL_QUESTIONS = {
    "Does the probability of informed trading forecast volatility or help decide trades?": {
        "67-vpin"
    },
    "Was the 120/240 bracket choice overfit after sweeping nine configurations?": {"72-pbo"},
    "Do fair value gaps continue on MES, MYM and M2K as well as MNQ?": {
        "52-fvg-cross-instrument",
        "40-fair-value-gaps",
    },
    "Is there an intraday calendar effect in direction or only in volatility?": {"43-time-of-day"},
    "What happens to my stop loss and take profit if I go offline?": {"35-protective-bracket"},
    "What are the Topstep combine rules like the daily loss limit and trailing drawdown?": {
        "05-topstep-constraints",
        "14-static-25k-recalibration",
    },
}


@pytest.mark.slow
def test_real_corpus_retrieval_finds_hand_labeled_notes(settings: Settings) -> None:
    notes = load_corpus(settings.notes_dir)
    assert len(notes) > 50
    for chunker in (FixedChunker(), RecursiveChunker()):
        limit = chunker.size if isinstance(chunker, FixedChunker) else chunker.max_tokens
        assert all(estimate_tokens(c.text) <= limit for c in chunk_corpus(chunker, notes))
    retriever = Retriever.from_settings(settings, embedder=TfidfSvdEmbedder())
    questions = [
        LabeledQuestion(question=q, relevant_note_ids=frozenset(ids))
        for q, ids in REAL_QUESTIONS.items()
    ]
    scores = evaluate(
        lambda q, depth: [h.note_id for h in retriever.search_notes(q, k=depth)], questions, k=5
    )
    # Baseline measured 2026-11-30 with TF-IDF/SVD, hybrid: 5 of 6 questions hit in the top 5.
    # The floor allows one more miss so a small corpus edit does not fail the suite.
    assert scores.recall_at_k >= 4 / 6
    assert scores.mrr >= 0.5
