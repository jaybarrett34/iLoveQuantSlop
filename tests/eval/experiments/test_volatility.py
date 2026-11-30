"""Volatility side test: accuracy against the median split."""

from __future__ import annotations

from ilqs.eval.experiments import volatility_side


def test_perfect_and_inverted_sources(make_label) -> None:
    vols = {f"w{i}": float(i) for i in range(10)}  # median 4.5
    labels = {w: make_label(w, 1.0, vol=v) for w, v in vols.items()}
    truth = {w: v > 4.5 for w, v in vols.items()}
    r = volatility_side({"llm": truth, "inverse": {w: not t for w, t in truth.items()}}, labels)
    by = {s.source: s for s in r.sources}
    assert by["llm"].accuracy.k == 10
    assert by["inverse"].accuracy.k == 0
    assert by["inverse"].mcnemar_vs_llm_p is not None
    assert by["inverse"].mcnemar_vs_llm_p < 0.01


def test_unparsed_llm_answers_are_not_called_unasked(make_label) -> None:
    labels = {f"w{i}": make_label(f"w{i}", 1.0, vol=float(i)) for i in range(4)}
    r = volatility_side({"persistence": {"w1": True}}, labels, llm_asked=4)
    assert "no usable answer to 4" in r.interpretation
