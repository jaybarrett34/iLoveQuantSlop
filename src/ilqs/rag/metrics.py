"""Retrieval metrics against labeled research questions.

Report:
    RAG evaluation (M3). For each hand-labeled question (``labels/rag_questions.csv``:
    question text and the note ids a correct answer needs), recall@k is the share
    of relevant notes found in the top k, and MRR is the mean of 1 / rank of the
    first relevant note. Computed at the note level so different chunkers are
    comparable. Feeds the retrieval ablation table (dense vs hybrid vs rerank).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import BaseModel, ConfigDict, Field


class LabeledQuestion(BaseModel):
    """A question and the ids of the notes that answer it."""

    model_config = ConfigDict(frozen=True)

    question: str
    relevant_note_ids: frozenset[str] = Field(min_length=1)


class RetrievalScores(BaseModel):
    """Mean metrics over a question set."""

    n: int
    k: int
    recall_at_k: float
    mrr: float
    per_question: list[dict[str, object]] = Field(default_factory=list)


def recall_at_k(ranked: Sequence[str], relevant: frozenset[str] | set[str], k: int) -> float:
    """Share of ``relevant`` ids among the first ``k`` of ``ranked`` (duplicates count once)."""
    if not relevant:
        raise ValueError("relevant must be non-empty")
    if k < 1:
        raise ValueError("k must be at least 1")
    return len(set(ranked[:k]) & set(relevant)) / len(relevant)


def reciprocal_rank(ranked: Sequence[str], relevant: frozenset[str] | set[str]) -> float:
    """1 / rank of the first relevant id, or 0 when none is ranked."""
    for i, item in enumerate(ranked, start=1):
        if item in relevant:
            return 1.0 / i
    return 0.0


def mrr(rankings: Sequence[Sequence[str]], relevants: Sequence[frozenset[str] | set[str]]) -> float:
    """Mean reciprocal rank over aligned (ranking, relevant set) pairs."""
    if len(rankings) != len(relevants):
        raise ValueError("rankings and relevants must align")
    if not rankings:
        raise ValueError("need at least one question")
    return sum(reciprocal_rank(r, rel) for r, rel in zip(rankings, relevants, strict=True)) / len(
        rankings
    )


def evaluate(
    search: Callable[[str, int], Sequence[str]], questions: Sequence[LabeledQuestion], k: int = 5
) -> RetrievalScores:
    """Run ``search(question, depth)`` for every question and score it.

    Args:
        search: Returns ranked note ids, best first.
        questions: Labeled questions.
        k: Cutoff for recall.

    Returns:
        Mean recall@k and MRR, plus one row per question.
    """
    if not questions:
        raise ValueError("need at least one question")
    rows: list[dict[str, object]] = []
    rankings: list[list[str]] = []
    for q in questions:
        ranked = list(search(q.question, max(k, 20)))
        rankings.append(ranked)
        rows.append(
            {
                "question": q.question,
                "recall": recall_at_k(ranked, q.relevant_note_ids, k),
                "rr": reciprocal_rank(ranked, q.relevant_note_ids),
                "top": ranked[:k],
            }
        )
    recall = sum(float(r["recall"]) for r in rows) / len(rows)  # type: ignore[arg-type]
    return RetrievalScores(
        n=len(rows),
        k=k,
        recall_at_k=recall,
        mrr=mrr(rankings, [q.relevant_note_ids for q in questions]),
        per_question=rows,
    )
