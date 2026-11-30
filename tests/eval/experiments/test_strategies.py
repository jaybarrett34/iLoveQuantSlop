"""Prompt strategy comparison on the same windows."""

from __future__ import annotations

from ilqs.eval.experiments import strategy_comparison


def test_better_strategy_is_named_and_tested_against_the_first(make_record, make_label) -> None:
    labels = {f"w{i}": make_label(f"w{i}", 1.0) for i in range(16)}
    recs = [make_record(f"w{i}", "down", strategy="zero_shot") for i in range(16)]
    recs += [make_record(f"w{i}", "up", strategy="cot") for i in range(16)]
    r = strategy_comparison(recs, labels, ["zero_shot", "cot"], seed=1, n_boot=100)
    rows = {x.strategy: x for x in r.rows}
    assert (rows["zero_shot"].hit_rate.k, rows["cot"].hit_rate.k) == (0, 16)
    assert rows["zero_shot"].mcnemar_vs_first_p is None
    assert r.p_value is not None
    assert r.p_value < 0.001
    assert "cot" in r.interpretation
