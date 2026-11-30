"""Warm-up history: indicators see it, the broker and the event stream never do."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from ilqs.api.fallbacks.market import SyntheticBarSource
from ilqs.core.models import BacktestEvent, StrategySpec
from ilqs.core.settings import REPO_ROOT
from ilqs.data.frame import datetime_to_ns
from ilqs.data.sessions import Session
from ilqs.sim import Backtester, MonteCarlo
from ilqs.strategy.io import load_spec

SEEDS = ("trend_pullback", "vwap_trend", "noise_band", "orb", "prior_day")
DAYS = tuple(date(2025, 3, d) for d in (10, 11, 12, 13, 14))


def seed_spec(name: str) -> StrategySpec:
    return load_spec(REPO_ROOT / "strategies" / f"{name}.yml")


def event_times(events: list[BacktestEvent]) -> list[datetime]:
    """Every timestamp a client would draw: bars, order placement, fills and trades."""
    out: list[datetime] = []
    for e in events:
        p = e.payload
        for key in ("ts", "placed_at", "entry_ts", "exit_ts"):
            if key in p:
                out.append(datetime.fromisoformat(str(p[key])))
    return out


@pytest.fixture(scope="module")
def replay() -> Backtester:
    return Backtester(source=SyntheticBarSource())


def test_prior_data_replay_streams_only_the_target_session(replay: Backtester) -> None:
    day = date(2025, 3, 14)
    events = replay.events(seed_spec("trend_pullback"), "prior_data", 0, "w", {"date": day})
    start, end = Session.rth_bounds(day)
    assert events[0].payload["warmup_bars"] > 20 * 390
    assert sum(e.kind == "bar" for e in events) == events[0].payload["bars_total"] == 390
    assert all(start <= t < end for t in event_times(events))
    assert min(event_times(events)) == start


def test_warmup_bars_are_never_traded(bars_factory) -> None:
    """A spec that would enter on every fresh bar: the history must still produce no fills."""
    history = bars_factory("warm-history", n=390, start=datetime.fromisoformat("2025-03-13T13:30Z"))
    target = bars_factory("warm-target", n=390)
    spec = seed_spec("orb").model_copy(
        update={
            "filters": [],
            "entry": seed_spec("orb").entry.model_copy(update={"when": "close > prev(close)"}),
        }
    )
    run = Backtester().run(spec, target, seed=1, history=history)
    assert run.result.bars == len(target)
    assert run.result.trades
    assert all(t.entry_ts >= target[0].ts for t in run.result.trades)
    streamed_bars = [s for k, s in run.steps if k == "bar"]
    assert streamed_bars[0]["ts"] == target[0].model_dump(mode="json")["ts"]
    assert len(streamed_bars) == len(target)


def test_warmup_makes_daily_filters_tradeable(replay: Backtester) -> None:
    """Without history ``daily_sma20`` is undefined and trend_pullback cannot trade."""
    spec = seed_spec("trend_pullback")
    source = SyntheticBarSource()
    with_history = sum(
        replay.events(spec, "prior_data", 0, "w", {"date": d})[-1].payload["trades"] for d in DAYS
    )
    bare = sum(
        Backtester().run(spec, source.bars(*Session.rth_bounds(d))).result.stats.trades
        for d in DAYS
    )
    assert bare == 0
    assert with_history > 0


@pytest.mark.parametrize("name", SEEDS)
def test_seed_strategy_trades_on_a_week_of_synthetic_sessions(
    replay: Backtester, name: str
) -> None:
    trades = sum(
        replay.events(seed_spec(name), "prior_data", 0, "w", {"date": d})[-1].payload["trades"]
        for d in DAYS
    )
    assert trades >= 2


def test_monte_carlo_streams_only_the_simulated_session() -> None:
    mc = MonteCarlo(Backtester(), sigma=6.0)
    history, session = mc.sample(7, 0)
    assert len(history) == 21 * 390
    assert history.ts[-1] < datetime_to_ns(session[0].ts)
    shown, summary = mc.run_with_steps(seed_spec("vwap_trend"), 20, 7)
    bars = [s for k, s in shown.steps if k == "bar"]
    assert len(bars) == shown.result.bars == 390
    assert shown.warmup == len(history)
    assert all(t.entry_ts >= session[0].ts for t in shown.result.trades)
    assert summary.trades > 0


def test_monte_carlo_warmup_lets_trend_pullback_trade() -> None:
    summary = MonteCarlo(Backtester(), sigma=6.0).run(seed_spec("trend_pullback"), 30, 7)
    bare = MonteCarlo(Backtester(), sigma=6.0, warmup_sessions=0).run(
        seed_spec("trend_pullback"), 30, 7
    )
    assert bare.trades == 0
    assert summary.trades > 0
