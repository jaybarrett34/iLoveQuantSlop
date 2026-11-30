"""Null gate: entries that peek at the future beat shuffled entries; bad timing does not."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from sim_helpers import TICK, EntrySignal, RuleEngine, make_spec

from ilqs.core.models import Bar, Side
from ilqs.core.seeds import rng
from ilqs.sim.backtest import Backtester
from ilqs.sim.montecarlo import random_walk
from ilqs.sim.null_gate import NullGate

RISK = 12 * TICK
HORIZON = 30


def _peeking(win: bool) -> RuleEngine:
    """Buys only when the next HORIZON bars hit the target first (win) or the stop first (lose)."""

    def rule(bars: Sequence[Bar], j: int) -> EntrySignal | None:
        c = bars[j].c
        stop, target = c - RISK, c + 2 * RISK
        for b in bars[j + 1 : j + 1 + HORIZON]:
            hit_stop, hit_target = b.l <= stop, b.h >= target + TICK
            if hit_stop or hit_target:
                ok = hit_target and not hit_stop if win else hit_stop and not hit_target
                return EntrySignal(j, Side.BUY, c + 2 * TICK, stop, target) if ok else None
        return None

    return RuleEngine(rule)


WALKS = ("null-walk", "null-walk-b", "null-walk-c")


@pytest.fixture(scope="module", params=WALKS)
def walk(request: pytest.FixtureRequest) -> list[Bar]:
    """Three named driftless walks, so the result is not one lucky path."""
    return random_walk(rng("t", request.param), sigma=1.5)


def _p(engine: RuleEngine, bars: list[Bar]) -> float:
    run = Backtester(lambda s: engine).run(make_spec(), bars, seed=3)
    assert len(run.result.trades) >= 5
    return NullGate(shuffles=100).test(run.result.trades, run.templates, bars, seed=3).p_value


# With 100 shuffles the smallest attainable p is 1/101. Entries that only ever pick
# winners sit far in the tail of shuffled timings on every walk, so 0.05 is loose.
def test_future_peeking_entries_get_a_small_p_value(walk) -> None:
    assert _p(_peeking(win=True), walk) <= 0.05


def test_entries_timed_to_lose_get_a_large_p_value(walk) -> None:
    assert _p(_peeking(win=False), walk) >= 0.95


def test_null_gate_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="trade"):
        NullGate().test([], [], random_walk(rng("t", "null-walk"), sigma=1.5), seed=0)
