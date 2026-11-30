"""Reciprocal rank fusion, checked against hand-worked values (Cormack et al. 2009, k=60)."""

from __future__ import annotations

import pytest

from ilqs.rag.fusion import reciprocal_rank_fusion


def test_rrf_matches_hand_computed_scores() -> None:
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60))
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["c"] == pytest.approx(1 / 62)


def test_rrf_orders_by_fused_score() -> None:
    order = [i for i, _ in reciprocal_rank_fusion([["a", "b"], ["b", "c"]])]
    assert order == ["b", "a", "c"]


def test_duplicates_within_one_list_count_once_at_best_rank() -> None:
    fused = dict(reciprocal_rank_fusion([["a", "a", "b"]], k=0))
    assert fused == {"a": pytest.approx(1.0), "b": pytest.approx(1 / 3)}


def test_weights_scale_each_list() -> None:
    fused = dict(reciprocal_rank_fusion([["a"], ["b"]], k=0, weights=[1.0, 3.0]))
    assert fused["b"] == pytest.approx(3 * fused["a"])


def test_mismatched_weights_raise() -> None:
    with pytest.raises(ValueError, match="weights"):
        reciprocal_rank_fusion([["a"]], weights=[1.0, 2.0])
