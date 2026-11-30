"""Framing: flip rate and McNemar between framings on the same windows."""

from __future__ import annotations

import pytest

from ilqs.eval.experiments import framing


def test_identical_calls_never_flip(make_record, make_label) -> None:
    labels = {f"w{i}": make_label(f"w{i}", 1.0) for i in range(20)}
    recs = [
        make_record(f"w{i}", "up", framing=f) for i in range(20) for f in ("table", "narrative")
    ]
    r = framing(recs, labels, ["table", "narrative"])
    assert r.pairs[0].flip_rate.k == 0
    assert r.p_value == pytest.approx(1.0)


def test_framing_that_reverses_every_call_is_detected(make_record, make_label) -> None:
    labels = {f"w{i}": make_label(f"w{i}", 1.0) for i in range(20)}
    recs = [make_record(f"w{i}", "up", framing="table") for i in range(20)]
    recs += [make_record(f"w{i}", "down", framing="narrative") for i in range(20)]
    r = framing(recs, labels, ["table", "narrative"])
    pair = r.pairs[0]
    assert (pair.flip_rate.k, pair.n) == (20, 20)
    # McNemar: 20 discordant pairs all one way, two-sided exact p = 2 * 0.5**20.
    assert pair.mcnemar_up_p == pytest.approx(2 * 0.5**20)
    assert (pair.hit_rate_a.k, pair.hit_rate_b.k) == (20, 0)


def test_holm_is_applied_across_framing_pairs(make_record, make_label) -> None:
    labels = {f"w{i}": make_label(f"w{i}", 1.0) for i in range(12)}
    frames = ("table", "narrative", "indicators")
    recs = [make_record(f"w{i}", "up", framing="table") for i in range(12)]
    recs += [
        make_record(f"w{i}", "down" if i < 8 else "up", framing=f)
        for i in range(12)
        for f in frames[1:]
    ]
    r = framing(recs, labels, list(frames))
    raw = min(p.mcnemar_up_p for p in r.pairs)
    assert r.p_value == pytest.approx(min(1.0, 3 * raw))
