"""Backtester: no event looks past the current bar, replays match, pacing only when asked."""

from __future__ import annotations

from datetime import datetime, timedelta

from sim_helpers import EntrySignal, bracket_every_bar, make_spec

from ilqs.core.models import BacktestEvent, Bar, Side
from ilqs.sim.backtest import Backtester


def _events(
    bt: Backtester, bars: list[Bar], bar_minutes: int = 1, **opts: object
) -> list[BacktestEvent]:
    return list(bt.stream(make_spec(bar_minutes=bar_minutes), "prior_data", 7, bars=bars, **opts))


def _event_time(e: BacktestEvent) -> datetime | None:
    p = e.payload
    key = {"fill": "ts", "trade_closed": "exit_ts", "order_placed": "placed_at"}.get(e.kind)
    return datetime.fromisoformat(p[key]) if key else None


def test_no_event_refers_to_a_bar_after_the_current_bar(bars_factory) -> None:
    bars = bars_factory(seed_name="bt-lookahead", n=200)
    events = _events(Backtester(lambda s: bracket_every_bar(8)), bars, bar_minutes=5)
    current: datetime | None = None
    checked = 0
    for e in events:
        if e.kind == "bar":
            ts = datetime.fromisoformat(e.payload["ts"])
            assert current is None or ts > current
            current = ts
        elif (t := _event_time(e)) is not None:
            assert current is not None
            assert t <= current + timedelta(minutes=1)
            checked += 1
    assert checked > 10  # the property was exercised on real fills and orders


def test_orders_start_filling_after_the_signal_bar_ends(bars_factory, backtester_for) -> None:
    bars = bars_factory(seed_name="bt-delay", n=60)
    j = 3  # 5-minute bar 3 covers 1-minute bars 15..19
    c = bars[19].c
    sig = EntrySignal(
        j, Side.BUY, c + 40.0, c - 40.0, c + 400.0
    )  # marketable: fills at the next open
    events = _events(backtester_for([sig]), bars, bar_minutes=5)
    entry = next(e for e in events if e.kind == "fill")
    assert datetime.fromisoformat(entry.payload["ts"]) == bars[20].ts
    assert entry.payload["price"] == bars[20].o


def test_replaying_the_same_input_gives_identical_results(bars_factory) -> None:
    bars = bars_factory(seed_name="bt-replay", n=390)
    bt = Backtester(lambda s: bracket_every_bar(8))
    a = bt.run(make_spec(), bars, seed=11)
    b = bt.run(make_spec(), bars, seed=11)
    assert a.result.trades  # non-trivial
    assert a.result == b.result
    assert a.steps == b.steps


def test_stream_ends_with_summary_matching_the_trades(bars_factory) -> None:
    bars = bars_factory(seed_name="bt-summary", n=120)
    events = _events(Backtester(lambda s: bracket_every_bar(8)), bars)
    assert events[0].kind == "start"
    assert events[-1].kind == "summary"
    assert [e.seq for e in events] == list(range(len(events)))
    closed = [e for e in events if e.kind == "trade_closed"]
    assert events[-1].payload["trades"] == len(closed)
    assert abs(events[-1].payload["net_usd"] - sum(e.payload["pnl_usd"] for e in closed)) < 1e-6


def test_trades_per_day_respect_the_spec_cap(bars_factory) -> None:
    bars = bars_factory(seed_name="bt-cap", n=390)
    run = Backtester(lambda s: bracket_every_bar(8)).run(make_spec(max_trades=3), bars)
    assert len(run.result.trades) == 3


def test_run_never_sleeps_and_stream_paces_only_with_speed(bars_factory) -> None:
    slept: list[float] = []
    bars = bars_factory(seed_name="bt-pace", n=50)
    bt = Backtester(lambda s: bracket_every_bar(8), sleep=slept.append, pace_seconds=10.0)
    bt.run(make_spec(), bars)
    _events(bt, bars)
    assert slept == []
    _events(bt, bars, speed=2.0)
    assert len(slept) == 50
    assert abs(sum(slept) - 5.0) < 1e-9  # 10 s at speed 1, so 5 s at speed 2


def test_missing_bars_yield_one_error_event(backtester_for) -> None:
    events = _events(backtester_for([]), [])
    assert [e.kind for e in events] == ["error"]
    assert events[0].payload["error_code"] == "E_DATA_MISSING"


def test_null_gate_p_value_is_attached_when_requested(bars_factory) -> None:
    bars = bars_factory(seed_name="bt-null", n=200)
    bt = Backtester(lambda s: bracket_every_bar(8), null_shuffles=20)
    p = bt.run(make_spec(), bars).result.stats.null_p_value
    assert p is not None
    assert 1 / 21 <= p <= 1.0
