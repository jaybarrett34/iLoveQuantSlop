"""FillModel properties: limits never worse than their price, stops never better than trigger."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from sim_helpers import TICK, tick_bar

from ilqs.core.models import MNQ, Bar, Fill, FillReason, Side
from ilqs.sim.fills import FillModel
from ilqs.sim.intrabar import IntrabarPath

sides = st.sampled_from([Side.BUY, Side.SELL])
offsets = st.integers(-50, 50)


def _model(seed: int) -> FillModel:
    return FillModel(IntrabarPath(seed))


def _on_grid(price: float) -> bool:
    return abs(price / TICK - round(price / TICK)) < 1e-9


@given(bar=tick_bar(), side=sides, off=offsets, seed=st.integers(0, 999), start=st.integers(0, 30))
def test_limit_never_fills_worse_than_its_price(
    bar: Bar, side: Side, off: int, seed: int, start: int
) -> None:
    price = bar.o + off * TICK
    t = _model(seed).limit(side, price, bar, 3, start)
    if t is not None:
        assert side.sign * (price - t.price) >= -1e-9
        assert _on_grid(t.price)
        assert t.point >= start


@given(bar=tick_bar(), side=sides, off=offsets, seed=st.integers(0, 999))
def test_limit_fills_only_when_price_trades_one_tick_through(
    bar: Bar, side: Side, off: int, seed: int
) -> None:
    price = bar.o + off * TICK
    t = _model(seed).limit(side, price, bar, 3)
    through = bar.l <= price - TICK if side is Side.BUY else bar.h >= price + TICK
    assert (t is not None) == through


@given(bar=tick_bar(), side=sides, off=offsets, seed=st.integers(0, 999), start=st.integers(0, 30))
def test_stop_never_fills_better_than_its_trigger(
    bar: Bar, side: Side, off: int, seed: int, start: int
) -> None:
    trigger = bar.o + off * TICK
    t = _model(seed).stop(side, trigger, bar, 3, start)
    if t is not None:
        assert side.sign * (t.price - trigger) >= -1e-9
        assert _on_grid(t.price)


@given(bar=tick_bar(), side=sides, off=offsets, seed=st.integers(0, 999))
def test_resting_stop_triggers_exactly_when_the_bar_reaches_it(
    bar: Bar, side: Side, off: int, seed: int
) -> None:
    trigger = bar.o + off * TICK
    t = _model(seed).stop(side, trigger, bar, 3)
    reached = bar.h >= trigger if side is Side.BUY else bar.l <= trigger
    assert (t is not None) == reached


def test_stop_gapped_through_fills_at_the_open(bars_factory) -> None:
    bar = Bar(ts=bars_factory(n=1)[0].ts, o=19_990.0, h=19_995.0, l=19_980.0, c=19_985.0)
    t = _model(0).stop(Side.SELL, 20_000.0, bar, 0)
    assert t is not None
    assert (t.point, t.price) == (0, 19_990.0)


def test_trade_pnl_is_net_of_round_turn_cost(bars_factory) -> None:
    ts = bars_factory(n=1)[0].ts
    entry = Fill(
        client_id="x", ts=ts, side=Side.BUY, qty=2, price=20_000.0, reason=FillReason.ENTRY
    )
    exit_ = Fill(
        client_id="x", ts=ts, side=Side.SELL, qty=2, price=20_005.0, reason=FillReason.TAKE_PROFIT
    )
    t = _model(0).trade(entry, exit_)
    # 5 points = 20 ticks gross; hand-worked: 20 - 2.77 = 17.23 ticks, x $0.50 x 2 contracts
    assert abs(t.pnl_ticks - 17.23) < 1e-9
    assert abs(t.pnl_usd - 17.23 * 0.5 * 2) < 1e-9
    assert MNQ.cost_ticks_round_turn == 2.77
