"""Contamination: pre versus post cutoff, split by window end time."""

from __future__ import annotations

import datetime as dt

import pytest

from ilqs.eval.config import CutoffSpec
from ilqs.eval.experiments import contamination

CUTOFFS = {"fake": CutoffSpec(date=dt.date(2026, 6, 30), match=["fake"])}
PRE = dt.datetime(2026, 6, 30, 20, 0, tzinfo=dt.UTC)  # on the cutoff day: still pre
POST = dt.datetime(2026, 7, 1, 14, 0, tzinfo=dt.UTC)


def test_pre_cutoff_advantage_is_detected(make_record, make_label) -> None:
    ids = [f"p{i}" for i in range(30)] + [f"q{i}" for i in range(30)]
    labels = {w: make_label(w, 2.0) for w in ids}
    ends = {w: PRE if w.startswith("p") else POST for w in ids}
    recs = [make_record(w, "up" if w.startswith("p") else "down") for w in ids]
    r = contamination(recs, labels, ends, CUTOFFS)
    m = r.models[0]
    assert (m.pre_hit_rate.k, m.pre_hit_rate.n, m.post_hit_rate.k, m.post_hit_rate.n) == (
        30,
        30,
        0,
        30,
    )
    assert m.gap == pytest.approx(1.0)
    assert r.p_value is not None
    assert r.p_value < 1e-6


def test_no_post_cutoff_windows_means_not_run(make_record, make_label) -> None:
    labels = {"a": make_label("a", 1.0)}
    r = contamination([make_record("a", "up")], labels, {"a": PRE}, CUTOFFS)
    assert r.p_value is None
    assert r.models[0].post_hit_rate.n == 0


def test_probe_scores_the_true_year_against_chance(make_record) -> None:
    ids = [f"w{i}" for i in range(12)]
    ends = {w: PRE for w in ids}
    probes = [make_record(w, None, arm="probe", answer="2026", confidence=None) for w in ids]
    r = contamination([], {}, ends, CUTOFFS, probe_records=probes, probe_years=range(2021, 2027))
    probe = r.models[0].probe
    assert probe is not None
    assert probe.within_true_year.k == 12
    assert probe.p_value == pytest.approx((1 / 6) ** 12)
