"""SignalEngine: causal signals, bracket geometry, session and per-day limits."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from hypothesis import given, settings
from hypothesis import strategies as st

from ilqs.core.models import MNQ, Bar, EntryRule, ExitRule, MarketConditions, Side, StrategySpec
from ilqs.core.timeutil import to_ct
from ilqs.data.sessions import Session
from ilqs.strategy.engine import BracketPricer, SignalEngine

BarsMaker = Callable[..., list[Bar]]
SpecMaker = Callable[..., StrategySpec]
PROPERTY = {"deadline": None, "database": None}


def _busy_spec() -> StrategySpec:
    """Fires often, both in and out of RTH, so the lookahead property has signals to compare."""
    return StrategySpec(
        name="busy",
        description="test",
        filters=["ema20 > 0"],
        entry=EntryRule(when="close > prev(close) and close > ema20", price="ema20"),
        exit=ExitRule(stop_atr_mult=1.0, target_r=1.5, flat_by_ct="14:45"),
        max_trades_per_day=5,
        conditions=MarketConditions(session="any"),
    )


@settings(max_examples=40, **PROPERTY)
@given(k_frac=st.floats(0.0, 1.0), seed=st.sampled_from(["la", "lb", "lc"]))
def test_signals_on_a_prefix_equal_full_signals_before_the_cut(
    bars_factory: BarsMaker, k_frac: float, seed: str
) -> None:
    bars = bars_factory(seed_name=seed, n=3 * 1440)
    engine = SignalEngine(_busy_spec())
    full = engine.signals(bars)
    assert len(full) > 10  # the property is only meaningful with signals present
    k = int(k_frac * len(bars))
    assert engine.signals(bars[:k]) == [s for s in full if s.index < k]


def test_buy_bracket_is_tick_aligned_with_target_r_times_the_stop(
    five_minute_bars: BarsMaker, make_spec: SpecMaker
) -> None:
    sigs = SignalEngine(make_spec()).signals(five_minute_bars(seed_name="bracket"))
    assert sigs
    for s in sigs:
        assert s.side is Side.BUY
        assert s.stop_price < s.limit_price < s.target_price
        for p in (s.limit_price, s.stop_price, s.target_price):
            assert MNQ.round_to_tick(p) == p
        risk = round((s.limit_price - s.stop_price) / MNQ.tick_size)
        reward = round((s.target_price - s.limit_price) / MNQ.tick_size)
        assert abs(reward - 2.0 * risk) <= 1  # target_r 2, rounded to whole ticks


def test_sell_bracket_puts_stop_above_and_target_below(
    five_minute_bars: BarsMaker, make_spec: SpecMaker
) -> None:
    spec = make_spec(entry=EntryRule(when="close < prev(close)", side=Side.SELL))
    sigs = SignalEngine(spec).signals(five_minute_bars(seed_name="bracket"))
    assert sigs
    assert all(s.side is Side.SELL and s.target_price < s.limit_price < s.stop_price for s in sigs)


def test_stop_ticks_override_atr_and_clamp_bounds_the_distance(make_spec: SpecMaker) -> None:
    fixed = BracketPricer(make_spec(exit=ExitRule(stop_atr_mult=None, stop_ticks=12, target_r=2)))
    assert fixed.bracket(20000.1, atr=50.0) == (20000.0, 19997.0, 20006.0)
    clamped = BracketPricer(make_spec(exit=ExitRule(stop_atr_mult=1.5, stop_clamp_ticks=(40, 80))))
    assert clamped.stop_ticks(atr=100.0) == 80  # 600 ticks clamped
    assert clamped.stop_ticks(atr=1.0) == 40  # 6 ticks clamped up
    assert clamped.bracket(20000.0, atr=float("nan")) is None  # ATR warmup: no signal


def test_rth_spec_signals_only_in_rth_and_before_flat_time(
    five_minute_bars: BarsMaker, make_spec: SpecMaker
) -> None:
    bars = five_minute_bars(seed_name="session")
    spec = make_spec(max_trades_per_day=20)
    sigs = SignalEngine(spec).signals(bars)
    assert sigs
    for s in sigs:
        ts = bars[s.index].ts
        assert Session.is_rth(ts)
        ct = to_ct(ts)
        assert ct.hour * 60 + ct.minute < 14 * 60 + 45 - spec.bar_minutes


def test_max_trades_per_day_caps_signals_per_trading_day(
    five_minute_bars: BarsMaker, make_spec: SpecMaker
) -> None:
    bars = five_minute_bars(seed_name="cap")
    uncapped = SignalEngine(make_spec(max_trades_per_day=20)).signals(bars)
    capped = SignalEngine(make_spec(max_trades_per_day=2)).signals(bars)
    per_day: dict[date, int] = {}
    for s in capped:
        d = Session.trading_day(bars[s.index].ts)
        per_day[d] = per_day.get(d, 0) + 1
    assert max(per_day.values()) == 2
    assert len(uncapped) > len(capped)
    # The cap keeps the earliest signals of each day.
    first_two = {}
    for s in uncapped:
        first_two.setdefault(Session.trading_day(bars[s.index].ts), []).append(s)
    assert capped == [s for day in sorted(first_two) for s in first_two[day][:2]]


def test_a_condition_that_stays_true_signals_once(
    five_minute_bars: BarsMaker, make_spec: SpecMaker
) -> None:
    bars = five_minute_bars(seed_name="edge")
    sigs = SignalEngine(make_spec(when="close > 0", max_trades_per_day=20)).signals(bars)
    # True on every bar, so the only rising edge is bar 0 (outside RTH): no RTH signal at all.
    assert sigs == []
    gated = make_spec(when="minute_of_day >= 600", max_trades_per_day=20)
    days = {Session.trading_day(bars[s.index].ts) for s in SignalEngine(gated).signals(bars)}
    n_sigs = len(SignalEngine(gated).signals(bars))
    assert n_sigs == len(days)  # one rising edge per day at 10:00 CT
