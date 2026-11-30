"""Net skill: hit rate and P&L after cost against a paired coin."""

from __future__ import annotations

import pytest

from ilqs.core.models import MNQ, Direction
from ilqs.eval.experiments import coin_direction, net_skill


def test_coin_is_fair_and_deterministic() -> None:
    ids = [f"w{i}" for i in range(4000)]
    ups = [coin_direction(w, seed=7) is Direction.UP for w in ids]
    # Fair coin: share within 4 standard errors (sqrt(0.25 / 4000) = 0.0079).
    assert abs(sum(ups) / len(ups) - 0.5) < 4 * 0.0079
    assert ups == [coin_direction(w, seed=7) is Direction.UP for w in ids]
    assert ups != [coin_direction(w, seed=8) is Direction.UP for w in ids]


def test_oracle_calls_score_every_hit_and_pay_cost(make_record, make_label) -> None:
    moves = [4.0, -2.0, 8.0, -6.0, 1.0, -3.0, 5.0, 2.0]
    labels = {f"w{i}": make_label(f"w{i}", m) for i, m in enumerate(moves)}
    recs = [make_record(f"w{i}", "up" if m > 0 else "down") for i, m in enumerate(moves)]
    r = net_skill(recs, labels, seed=1, n_boot=200)
    assert (r.hit_rate.k, r.hit_rate.n) == (8, 8)
    assert r.p_value == pytest.approx(0.5**8)
    expected = sum(abs(m) / MNQ.tick_size - MNQ.cost_ticks_round_turn for m in moves) / 8
    assert r.pnl_ticks.mean == pytest.approx(expected)


def test_flat_calls_abstain_and_failures_are_counted(make_record, make_label) -> None:
    labels = {w: make_label(w, 3.0) for w in ("a", "b", "c")}
    recs = [
        make_record("a", "up"),
        make_record("b", "flat"),
        make_record("c", None, status="parse_error", confidence=None),
    ]
    r = net_skill(recs, labels, seed=1, n_boot=200)
    assert r.n == 1
    assert (r.n_calls, r.n_ok) == (3, 2)
    assert (r.flat_rate.k, r.flat_rate.n) == (1, 2)


def test_coin_is_paired_on_the_traded_windows(make_record, make_label) -> None:
    labels = {f"w{i}": make_label(f"w{i}", 2.0) for i in range(30)}
    recs = [make_record(f"w{i}", "up") for i in range(10)]
    r = net_skill(recs, labels, seed=3, n_boot=200)
    coin_hits = sum(coin_direction(f"w{i}", 3) is Direction.UP for i in range(10))
    assert (r.coin_hit_rate.k, r.coin_hit_rate.n) == (coin_hits, 10)
