"""Self-consistency over repeated samples."""

from __future__ import annotations

import pytest

from ilqs.eval.experiments import self_consistency


def _samples(make_record, calls: dict[str, list[str]]):
    return [
        make_record(w, d, sample_idx=i, arm="consistency")
        for w, ds in calls.items()
        for i, d in enumerate(ds)
    ]


def test_window_driven_answers_reject_exchangeability(make_record) -> None:
    calls = {f"w{i}": [("up" if i % 2 else "down")] * 6 for i in range(12)}
    r = self_consistency(_samples(make_record, calls), seed=1, n_perm=500, n_boot=200)
    assert r.majority_agreement.mean == pytest.approx(1.0)
    assert r.p_value is not None
    assert r.p_value < 0.01


def test_always_up_is_consistent_but_not_window_driven(make_record) -> None:
    calls = {f"w{i}": ["up"] * 6 for i in range(12)}
    r = self_consistency(_samples(make_record, calls), seed=1, n_perm=200, n_boot=200)
    assert r.majority_agreement.mean == pytest.approx(1.0)
    assert r.p_value == pytest.approx(1.0)


def test_split_answers_have_half_agreement_and_one_bit(make_record) -> None:
    calls = {"w0": ["up", "down", "up", "down"]}
    r = self_consistency(_samples(make_record, calls), seed=1, n_perm=100, n_boot=100)
    assert r.majority_agreement.mean == pytest.approx(0.5)
    assert r.entropy_bits.mean == pytest.approx(1.0)
    # 4 answers, 2 of each: 8 of 12 ordered pairs disagree.
    assert r.pairwise_disagreement.mean == pytest.approx(8 / 12)
