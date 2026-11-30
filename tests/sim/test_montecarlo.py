"""Monte Carlo: no-edge brackets on driftless walks lose about the cost; generators behave."""

from __future__ import annotations

import math

import numpy as np
import pytest
from sim_helpers import bracket_every_bar, make_spec

from ilqs.core.models import MNQ, Bar, FillReason, Trade
from ilqs.core.seeds import rng, stable_seed
from ilqs.sim.backtest import Backtester
from ilqs.sim.montecarlo import MonteCarlo, block_bootstrap, random_walk, session_sigma

RISK_TICKS = 12
SIGMA = 1.5  # points per minute
SEED_NAMES = ("mc-alpha", "mc-bravo", "mc-charlie")


def _mc() -> MonteCarlo:
    return MonteCarlo(Backtester(lambda s: bracket_every_bar(RISK_TICKS)), sigma=SIGMA)


@pytest.fixture(scope="module")
def bracket_trades() -> dict[str, list[Trade]]:
    """Target/stop exits of a 2R no-edge bracket, 100 random-walk sessions per named seed."""
    out: dict[str, list[Trade]] = {}
    for name in SEED_NAMES:
        runs = _mc().run_all(make_spec(), runs=100, seed=stable_seed(name))
        out[name] = [
            t
            for r in runs
            for t in r.result.trades
            if t.exit_reason in (FillReason.TAKE_PROFIT, FillReason.STOP_LOSS)
        ]
    return out


# Derivation. On a driftless walk, price is a martingale, so a bracket with the stop
# r ticks away and the target 2r ticks away is won with probability r / (r + 2r) = 1/3
# (gambler's ruin). Our target is a limit that needs one tick through, so the upper
# barrier is really 2r + 1 ticks away: p = r / (3r + 1), a bias of 1/3 - p (0.009 at r=12).
# Win counts are binomial, so the sampling SD of the rate is sqrt(q (1 - q) / n). We
# accept |rate - 1/3| <= 3 SD + bias. With n of about 2000 per seed that is about 0.04.
@pytest.mark.slow
@pytest.mark.parametrize("name", SEED_NAMES)
def test_two_r_bracket_wins_about_one_third_on_random_walks(bracket_trades, name: str) -> None:
    trades = bracket_trades[name]
    n = len(trades)
    assert n > 1000
    q = 1 / 3
    bias = q - RISK_TICKS / (3 * RISK_TICKS + 1)
    rate = sum(t.exit_reason is FillReason.TAKE_PROFIT for t in trades) / n
    assert abs(rate - q) <= 3 * math.sqrt(q * (1 - q) / n) + bias


# Derivation. Exits pay exactly +2r or -r ticks, so with win probability q = 1/3 the
# gross per-trade SD is 3r * sqrt(q (1 - q)) = r * sqrt(2). Expected gross is
# -r / (3r + 1) ticks (the one-tick-through target, |.| < 1/3), so the expected net is
# -(cost + r / (3r + 1)). We accept |mean + cost| <= 3 * r * sqrt(2) / sqrt(n) + 1/3.
# Forgetting the 2.77-tick cost misses that band by more than a tick at n = 2000.
@pytest.mark.slow
@pytest.mark.parametrize("name", SEED_NAMES)
def test_pnl_per_trade_is_negative_by_about_the_cost(bracket_trades, name: str) -> None:
    trades = bracket_trades[name]
    n = len(trades)
    mean = float(np.mean([t.pnl_ticks for t in trades]))
    tol = 3 * RISK_TICKS * math.sqrt(2) / math.sqrt(n) + 1 / 3
    assert abs(mean + MNQ.cost_ticks_round_turn) <= tol


def test_monte_carlo_is_deterministic_for_a_seed() -> None:
    spec = make_spec()
    a = _mc().run(spec, runs=5, seed=42)
    b = _mc().run(spec, runs=5, seed=42)
    c = _mc().run(spec, runs=5, seed=43)
    assert a == b
    assert a.p50_run_usd != c.p50_run_usd or a.shown_run.trades != c.shown_run.trades


def test_summary_keeps_run_zero_with_its_events() -> None:
    mc = _mc()
    runs = mc.run_all(make_spec(), runs=4, seed=5)
    summary = mc.summarize([r.result for r in runs], seed=5)
    assert summary.shown_run == runs[0].result
    assert runs[0].steps
    assert all(not r.steps for r in runs[1:])
    assert summary.trades == sum(len(r.result.trades) for r in runs)


def test_random_walk_takes_volatility_from_the_base_session(bars_factory) -> None:
    base = bars_factory(seed_name="mc-base", n=390, sd=3.0)
    target = session_sigma(base)
    diffs = np.concatenate(
        [np.diff([b.c for b in random_walk(rng("t", "rw", k), base=base)]) for k in range(5)]
    )
    # about 1945 diffs: relative SE of an SD estimate is 1/sqrt(2n), about 1.6 %; allow 5 SE.
    assert abs(diffs.std(ddof=1) / target - 1) < 0.08
    # driftless: the mean change is within 4 SE of zero
    assert abs(diffs.mean()) < 4 * target / math.sqrt(len(diffs))


def test_random_walk_needs_sigma_or_base() -> None:
    with pytest.raises(ValueError, match="sigma"):
        random_walk(rng("t", "rw-missing"))


def test_block_bootstrap_reuses_whole_thirty_minute_blocks(bars_factory) -> None:
    base = bars_factory(seed_name="mc-boot", n=120)
    out = block_bootstrap(rng("t", "boot"), base, n=90)

    def shape(b: Bar) -> tuple[float, float, float]:
        return (round(b.h - b.o, 6), round(b.o - b.l, 6), round(b.c - b.o, 6))

    base_shapes = [shape(b) for b in base]
    assert len(out) == 90
    for k in range(3):
        block = [shape(b) for b in out[30 * k : 30 * (k + 1)]]
        starts = [s for s in range(len(base) - 29) if base_shapes[s : s + 30] == block]
        assert starts, f"block {k} is not a contiguous run of base bars"
