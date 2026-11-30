"""Calibration over directional calls."""

from __future__ import annotations

import pytest

from ilqs.eval.experiments import calibration


def test_scores_only_directional_calls(make_record, make_label) -> None:
    labels = {w: make_label(w, 1.0) for w in ("a", "b", "c")}
    recs = [make_record("a", "up", 0.9), make_record("b", "down", 0.7), make_record("c", "flat")]
    r = calibration(recs, labels, n_bins=5)
    assert r.n == 2
    # Hit on a (0.9), miss on b (0.7): Brier (0.01 + 0.49) / 2.
    assert r.brier == pytest.approx(0.25)
    assert r.overconfidence_gap == pytest.approx(0.8 - 0.5)


def test_confident_misses_are_flagged_overconfident(make_record, make_label) -> None:
    labels = {f"w{i}": make_label(f"w{i}", -1.0) for i in range(30)}
    recs = [make_record(f"w{i}", "up", 0.9) for i in range(30)]
    r = calibration(recs, labels)
    assert r.p_value is not None
    assert r.p_value < 0.001
    assert "overconfident" in r.interpretation


def test_empty_input_is_not_run(make_label) -> None:
    r = calibration([], {"a": make_label("a", 1.0)})
    assert (r.n, r.p_value, r.brier) == (0, None, None)
