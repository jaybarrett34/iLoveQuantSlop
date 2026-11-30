"""recall@k and MRR, against hand-worked values."""

from __future__ import annotations

import pytest

from ilqs.rag.metrics import LabeledQuestion, evaluate, mrr, recall_at_k, reciprocal_rank


def test_recall_at_k_counts_relevant_ids_in_the_cutoff() -> None:
    ranked = ["a", "b", "c", "d"]
    assert recall_at_k(ranked, {"b", "d"}, k=2) == pytest.approx(0.5)
    assert recall_at_k(ranked, {"b", "d"}, k=4) == pytest.approx(1.0)
    assert recall_at_k(ranked, {"z"}, k=4) == 0.0


def test_recall_counts_a_repeated_id_once() -> None:
    assert recall_at_k(["a", "a"], {"a", "b"}, k=2) == pytest.approx(0.5)


def test_reciprocal_rank_is_one_over_first_relevant_rank() -> None:
    assert reciprocal_rank(["x", "y", "a"], {"a"}) == pytest.approx(1 / 3)
    assert reciprocal_rank(["x"], {"a"}) == 0.0


def test_mrr_averages_over_questions() -> None:
    assert mrr([["a", "b"], ["c", "d"]], [{"b"}, {"z"}]) == pytest.approx(0.25)


def test_evaluate_scores_a_search_function() -> None:
    table = {"q1": ["n1", "n2"], "q2": ["n3", "n2", "n1"]}
    questions = [
        LabeledQuestion(question="q1", relevant_note_ids=frozenset({"n1"})),
        LabeledQuestion(question="q2", relevant_note_ids=frozenset({"n1", "n2"})),
    ]
    scores = evaluate(lambda q, depth: table[q][:depth], questions, k=2)
    assert scores.n == 2
    assert scores.recall_at_k == pytest.approx((1.0 + 0.5) / 2)
    assert scores.mrr == pytest.approx((1.0 + 0.5) / 2)
    assert scores.per_question[1]["top"] == ["n3", "n2"]


def test_bad_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        recall_at_k(["a"], set(), k=1)
    with pytest.raises(ValueError, match="at least 1"):
        recall_at_k(["a"], {"a"}, k=0)
    with pytest.raises(ValueError, match="at least one question"):
        evaluate(lambda q, d: [], [])
