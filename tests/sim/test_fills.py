"""FillModel properties: limits never worse than their price, stops never better than trigger."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from sim_helpers import T0, TICK, tick_bar

from ilqs.core.models import Bar, Fill, FillReason, Side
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
        assert t.point >= start


@given(bar=tick_bar(), side=sides, off=offsets, seed=st.integers(0, 999))
def test_resting_stop_triggers_exactly_when_the_bar_reaches_it(
    bar: Bar, side: Side, off: int, seed: int
) -> None:
    trigger = bar.o + off * TICK
    t = _model(seed).stop(side, trigger, bar, 3)
    reached = bar.h >= trigger if side is Side.BUY else bar.l <= trigger
    assert (t is not None) == reached


# A bar that sits entirely below 20 000: it opens 10 points under a resting order at 20 000.
GAP_DOWN = Bar(ts=T0, o=19_990.0, h=19_995.0, l=19_980.0, c=19_985.0)


def test_stop_gapped_through_fills_at_the_open() -> None:
    t = _model(0).stop(Side.SELL, 20_000.0, GAP_DOWN, 0)
    assert t is not None
    assert (t.point, t.price) == (0, 19_990.0)


def test_buy_stop_gapped_through_fills_at_the_higher_open() -> None:
    gap_up = Bar(ts=T0, o=20_010.0, h=20_015.0, l=20_005.0, c=20_012.0)
    t = _model(0).stop(Side.BUY, 20_000.0, gap_up, 0)
    assert t is not None
    assert (t.point, t.price) == (0, 20_010.0)


def test_resting_limit_gapped_through_fills_at_the_better_open() -> None:
    t = _model(0).limit(Side.BUY, 20_000.0, GAP_DOWN, 0)
    assert t is not None
    assert (t.point, t.price) == (0, 19_990.0)


def test_sell_limit_gapped_through_fills_at_the_higher_open() -> None:
    gap_up = Bar(ts=T0, o=20_010.0, h=20_015.0, l=20_005.0, c=20_012.0)
    t = _model(0).limit(Side.SELL, 20_000.0, gap_up, 0)
    assert t is not None
    assert (t.point, t.price) == (0, 20_010.0)


def test_limit_placed_mid_bar_gets_its_own_price_not_the_open() -> None:
    # Every path point is below 20 000, so the order fills at its first live second,
    # but it was not resting at the open: no gap improvement.
    t = _model(0).limit(Side.BUY, 20_000.0, GAP_DOWN, 0, start=5)
    assert t is not None
    assert (t.point, t.price) == (5, 20_000.0)


def test_stop_going_live_mid_bar_already_through_fills_at_that_price() -> None:
    # The whole bar is under the 20 000 sell stop. Live from second 5, it fills at the
    # price of second 5 (worse than the trigger), not at the trigger.
    path = IntrabarPath(0).prices(GAP_DOWN, 0)
    t = _model(0).stop(Side.SELL, 20_000.0, GAP_DOWN, 0, start=5)
    assert t is not None
    assert t.point == 5
    assert t.price == _model(0).adverse_tick(path[5], Side.SELL)
    assert t.price < 20_000.0


def test_off_grid_stop_trigger_fills_on_the_adverse_tick() -> None:
    # Opens above a sell stop at 19 999.90 (between ticks) and falls through it: the
    # fill rounds down to 19 999.75, never up to the nearer 20 000.00 above the trigger.
    falling = Bar(ts=T0, o=20_001.0, h=20_002.0, l=19_995.0, c=19_996.0)
    t = _model(0).stop(Side.SELL, 19_999.9, falling, 0)
    assert t is not None
    assert t.point > 0
    assert t.price == 19_999.75


def test_off_grid_prices_round_against_the_trader() -> None:
    m = _model(0)
    assert m.adverse_tick(20_000.1, Side.BUY) == 20_000.25
    assert m.adverse_tick(20_000.1, Side.SELL) == 20_000.0
    assert m.adverse_tick(20_000.25, Side.BUY) == 20_000.25
    assert m.adverse_tick(20_000.25, Side.SELL) == 20_000.25


@given(bar=tick_bar(), side=sides, seed=st.integers(0, 999), risk=st.integers(1, 30))
def test_bracket_exit_is_the_leg_the_path_reaches_first(
    bar: Bar, side: Side, seed: int, risk: int
) -> None:
    # Independent re-derivation from the raw path: the stop leg fires when the path
    # reaches the stop, the target leg when it trades one tick through the target.
    s = side.sign
    stop, target = bar.o - s * risk * TICK, bar.o + s * 2 * risk * TICK
    path = IntrabarPath(seed).prices(bar, 3)
    stop_hits = [i for i, p in enumerate(path) if s * (stop - p) >= -1e-9]
    target_hits = [i for i, p in enumerate(path) if s * (p - target) >= TICK - 1e-9]
    out = _model(seed).bracket_exit(side, stop, target, bar, 3)
    if not stop_hits and not target_hits:
        assert out is None
        return
    assert out is not None
    touch, reason = out
    first_stop = stop_hits[0] if stop_hits else 10**9
    first_target = target_hits[0] if target_hits else 10**9
    if first_stop <= first_target:
        assert (reason, touch.point) == (FillReason.STOP_LOSS, first_stop)
    else:
        assert (reason, touch.point, touch.price) == (FillReason.TAKE_PROFIT, first_target, target)


def test_trade_pnl_is_net_of_round_turn_cost() -> None:
    ts = T0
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


def test_short_trade_pnl_is_signed_by_side() -> None:
    entry = Fill(
        client_id="s", ts=T0, side=Side.SELL, qty=1, price=20_000.0, reason=FillReason.ENTRY
    )
    exit_ = Fill(
        client_id="s", ts=T0, side=Side.BUY, qty=1, price=20_002.5, reason=FillReason.STOP_LOSS
    )
    t = _model(0).trade(entry, exit_)
    # Short, price rose 2.5 points = 10 ticks against: -10 - 2.77 = -12.77 ticks, x $0.50.
    assert abs(t.pnl_ticks + 12.77) < 1e-9
    assert abs(t.pnl_usd + 12.77 * 0.5) < 1e-9
