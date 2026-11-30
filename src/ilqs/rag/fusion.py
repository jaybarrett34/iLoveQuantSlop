"""Reciprocal rank fusion of several ranked lists.

Report:
    Hybrid search (M3, advanced RAG). RRF merges the dense and BM25 rankings
    (and the rankings for each rewritten query) using only ranks, so the two
    score scales never need calibrating against each other. Cormack, Clarke and
    Buettcher (2009), with the usual constant k = 60.
"""

from __future__ import annotations

from collections.abc import Sequence


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]], k: int = 60, weights: Sequence[float] | None = None
) -> list[tuple[str, float]]:
    """Fuse ranked id lists by summing ``weight / (k + rank)``.

    Args:
        rankings: Each list is ids, best first. Duplicates within one list count once
            (at their best rank).
        k: Damping constant; larger values flatten the advantage of top ranks.
        weights: Optional per-list weights, default 1.0 each.

    Returns:
        (id, fused score), best first. Ties keep first-seen order.
    """
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("weights must match rankings")
    if k < 0:
        raise ValueError("k must be non-negative")
    scores: dict[str, float] = {}
    for i, ranking in enumerate(rankings):
        w = 1.0 if weights is None else float(weights[i])
        seen: set[str] = set()
        for rank, item in enumerate(ranking, start=1):
            if item in seen:
                continue
            seen.add(item)
            scores[item] = scores.get(item, 0.0) + w / (k + rank)
    return sorted(scores.items(), key=lambda kv: -kv[1])
