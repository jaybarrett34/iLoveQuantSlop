"""SimBroker: OCO brackets, creation-bar rule, idempotency, flattening."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st
from sim_helpers import T0, TICK, bar_chain

from ilqs.core.models import Bar, BracketOrder, FillReason, OrderType, Side
from ilqs.sim.broker import SimBroker

ENTRY = 20_000.0


def _bracket(side: Side = Side.BUY, client_id: str = "b1", risk_ticks: int = 8) -> BracketOrder:
    s = side.sign
    r = risk_ticks * TICK
    return BracketOrder(
        client_id=client_id,
        side=side,
        qty=1,
        price=ENTRY,
        stop_loss=ENTRY - s * r,
        take_profit=ENTRY + s * 2 * r,
    )


def _wide(ts_i: int, order: BracketOrder) -> Bar:
    lo = min(order.stop_loss, order.take_profit) - 4 * TICK
    hi = max(order.stop_loss, order.take_profit) + 4 * TICK
    return Bar(ts=T0 + timedelta(minutes=ts_i), o=ENTRY, h=hi, l=lo, c=ENTRY)


@given(
    prefix=bar_chain(min_size=0, max_size=8),
    side=st.sampled_from([Side.BUY, Side.SELL]),
    seed=st.integers(0, 999),
)
def test_bracket_closes_by_exactly_one_of_target_or_stop(
    prefix: list[Bar], side: Side, seed: int
) -> None:
    order = _bracket(side)
    broker = SimBroker(seed=seed)
    broker.submit(order)
    tail = [_wide(len(prefix) + k, order) for k in range(3)]  # guarantees entry then exit
    fills = [f for b in prefix + tail for f in broker.step(b).fills]
    exits = [f for f in fills if f.reason is not FillReason.ENTRY]
    assert [f.reason for f in fills].count(FillReason.ENTRY) == 1
    assert len(exits) == 1
    assert exits[0].reason in (FillReason.TAKE_PROFIT, FillReason.STOP_LOSS)
    assert broker.position() == (0, None)
    assert len(broker.trades) == 1


def test_order_never_fills_in_the_bar_that_created_it() -> None:
    order = _bracket()
    broker = SimBroker()
    first = _wide(0, order)
    assert broker.step(first).fills == []
    broker.submit(order)  # created while bar 0 is the latest bar
    assert broker.step(first, index=0).fills == []
    assert broker.step(_wide(1, order), index=1).fills  # bar 1 may fill


def test_resubmitting_same_client_id_is_idempotent() -> None:
    broker = SimBroker()
    a = broker.submit(_bracket())
    b = broker.submit(_bracket())
    assert a == b
    assert len(broker.working_orders()) == 1


def test_position_reports_signed_qty_and_entry_price() -> None:
    order = _bracket(Side.SELL)
    broker = SimBroker()
    broker.submit(order)
    # rises 2 ticks through the sell limit, never reaches stop or target
    broker.step(Bar(ts=T0, o=ENTRY - TICK, h=ENTRY + 2 * TICK, l=ENTRY - TICK, c=ENTRY))
    assert broker.position() == (-1, ENTRY)


def test_cancel_all_removes_working_orders_but_keeps_the_position() -> None:
    broker = SimBroker()
    broker.submit(_bracket(client_id="filled"))
    broker.submit(
        _bracket(client_id="pending").model_copy(
            update={
                "price": ENTRY - 20 * TICK,
                "stop_loss": ENTRY - 28 * TICK,
                "take_profit": ENTRY + 20 * TICK,
            }
        )
    )
    broker.step(Bar(ts=T0, o=ENTRY + TICK, h=ENTRY + TICK, l=ENTRY - 2 * TICK, c=ENTRY))
    assert broker.position()[0] == 1
    assert broker.cancel_all() == 3  # one entry + two protective legs
    assert broker.working_orders() == []
    assert broker.position()[0] == 1
    fills = broker.flatten()
    assert [f.reason for f in fills] == [FillReason.FLATTEN]
    assert broker.position() == (0, None)


def test_session_end_flattens_at_first_bar_after_flat_by() -> None:
    broker = SimBroker(flat_by="08:32")
    broker.submit(_bracket())
    broker.step(Bar(ts=T0, o=ENTRY + TICK, h=ENTRY + TICK, l=ENTRY - TICK, c=ENTRY))
    broker.step(Bar(ts=T0 + timedelta(minutes=1), o=ENTRY, h=ENTRY + TICK, l=ENTRY - TICK, c=ENTRY))
    assert broker.position()[0] == 1
    closing = Bar(
        ts=T0 + timedelta(minutes=2), o=ENTRY + TICK, h=ENTRY + 2 * TICK, l=ENTRY, c=ENTRY
    )
    fills = broker.step(closing).fills
    assert [(f.reason, f.price, f.ts) for f in fills] == [
        (FillReason.SESSION_END, ENTRY + TICK, closing.ts)
    ]
    assert broker.working_orders() == []


def test_market_entry_fills_at_next_open() -> None:
    broker = SimBroker()
    broker.submit(
        BracketOrder(
            client_id="m",
            side=Side.BUY,
            qty=1,
            type=OrderType.MARKET,
            stop_loss=ENTRY - 10,
            take_profit=ENTRY + 10,
        )
    )
    fills = broker.step(Bar(ts=T0, o=ENTRY, h=ENTRY + TICK, l=ENTRY - TICK, c=ENTRY)).fills
    assert [(f.reason, f.price) for f in fills] == [(FillReason.ENTRY, ENTRY)]


def _order(client_id: str, price: float, kind: OrderType = OrderType.LIMIT) -> BracketOrder:
    return BracketOrder(
        client_id=client_id,
        side=Side.BUY,
        qty=1,
        type=kind,
        price=price,
        stop_loss=ENTRY - 10.0,
        take_profit=ENTRY + 10.0,
    )


def _quiet(ts_i: int, o: float = ENTRY, h: float = ENTRY + TICK, lo: float = ENTRY - TICK) -> Bar:
    return Bar(ts=T0 + timedelta(minutes=ts_i), o=o, h=h, l=lo, c=o)


def test_cancel_stops_a_pending_entry_and_reports_what_it_did() -> None:
    broker = SimBroker()
    broker.submit(_order("p", ENTRY - 5.0))
    assert broker.cancel("p") is True
    assert broker.cancel("p") is False  # already cancelled
    assert broker.cancel("unknown") is False
    assert broker.step(_quiet(0, lo=ENTRY - 20.0)).fills == []  # trades through, but cancelled
    assert not broker.has_exposure()


def test_cancel_does_not_touch_an_open_position() -> None:
    broker = SimBroker()
    broker.submit(_order("open", ENTRY))
    broker.step(_quiet(0, o=ENTRY + TICK, lo=ENTRY - 2 * TICK))
    assert broker.position()[0] == 1
    assert broker.cancel("open") is False
    assert broker.position()[0] == 1


def test_cancel_all_counts_entries_and_both_protective_legs() -> None:
    broker = SimBroker()
    broker.submit(_order("a", ENTRY))
    broker.submit(_order("b", ENTRY - 2 * TICK))
    broker.step(_quiet(0, o=ENTRY + TICK, lo=ENTRY - 3 * TICK))
    assert broker.position()[0] == 2
    assert broker.cancel_all() == 4  # two open brackets, two legs each


def test_cancel_all_on_pending_entries_leaves_no_exposure() -> None:
    broker = SimBroker()
    broker.submit(_order("p", ENTRY - 5.0))
    assert broker.cancel_all() == 1
    assert not broker.has_exposure()
    assert broker.working_orders() == []


def test_position_averages_entry_prices_across_brackets() -> None:
    broker = SimBroker()
    broker.submit(_order("a", ENTRY))
    broker.submit(_order("b", ENTRY - 2.0))
    # Opens above both limits and trades through both: fills at 20 000 and 19 998.
    broker.step(_quiet(0, o=ENTRY + 1.0, h=ENTRY + 1.0, lo=ENTRY - 2.5))
    assert broker.position() == (2, ENTRY - 1.0)


def test_buy_stop_entry_fills_at_its_trigger_only_when_reached() -> None:
    broker = SimBroker()
    broker.submit(_order("s", ENTRY + 2.0, OrderType.STOP))
    assert broker.step(_quiet(0, h=ENTRY + 1.75)).fills == []
    fills = broker.step(_quiet(1, h=ENTRY + 3.0)).fills
    assert [(f.reason, f.price) for f in fills] == [(FillReason.ENTRY, ENTRY + 2.0)]


def test_account_balance_includes_realized_pnl() -> None:
    broker = SimBroker(balance=50_000.0)
    broker.submit(
        BracketOrder(
            client_id="m",
            side=Side.BUY,
            qty=1,
            type=OrderType.MARKET,
            stop_loss=ENTRY - 10,
            take_profit=ENTRY + 10,
        )
    )
    broker.step(Bar(ts=T0, o=ENTRY, h=ENTRY + 3.0, l=ENTRY, c=ENTRY + 2.5))
    assert broker.account().balance == 50_000.0
    fills = broker.flatten()
    assert [(f.reason, f.price) for f in fills] == [(FillReason.FLATTEN, ENTRY + 2.5)]
    assert fills[0].ts == T0 + timedelta(seconds=59)  # stamped to the bar's last second
    # 2.5 points = 10 ticks, less 2.77 ticks cost, at $0.50 a tick: +$3.615.
    assert abs(broker.account().balance - 50_003.615) < 1e-9


def test_a_new_trading_day_flattens_before_flat_by() -> None:
    broker = SimBroker(flat_by="14:45")
    broker.submit(_order("a", ENTRY))
    broker.step(_quiet(0, o=ENTRY + TICK, lo=ENTRY - 2 * TICK))
    assert broker.position()[0] == 1
    monday_open = Bar(
        ts=datetime(2025, 3, 17, 13, 30, tzinfo=UTC), o=ENTRY + 1.0, h=ENTRY + 2, l=ENTRY, c=ENTRY
    )  # Monday 08:30 CT, before 14:45 but a new trading day
    fills = broker.on_bar(monday_open)
    assert [(f.reason, f.price) for f in fills] == [(FillReason.SESSION_END, ENTRY + 1.0)]
    assert broker.position() == (0, None)


def test_close_out_before_any_bar_is_empty() -> None:
    broker = SimBroker()
    broker.submit(_order("p", ENTRY))
    update = broker.close_out()
    assert (update.fills, update.trades) == ([], [])
    assert broker.working_orders() == []


def test_flatten_also_cancels_pending_entries() -> None:
    broker = SimBroker()
    broker.submit(_order("open", ENTRY))
    broker.submit(_order("pending", ENTRY - 5.0))
    broker.step(_quiet(0, o=ENTRY + TICK, lo=ENTRY - 2 * TICK))
    assert [f.reason for f in broker.flatten()] == [FillReason.FLATTEN]
    assert broker.working_orders() == []
    assert not broker.has_exposure()
    assert broker.step(_quiet(1, lo=ENTRY - 20.0)).fills == []


def test_gap_through_limit_and_stop_exits_next_second_below_the_trigger() -> None:
    broker = SimBroker()
    broker.submit(
        BracketOrder(
            client_id="g",
            side=Side.BUY,
            qty=1,
            price=ENTRY,
            stop_loss=ENTRY - 5.0,
            take_profit=ENTRY + 10.0,
        )
    )
    # Opens 10 points under the limit and never trades back up to the stop: the entry
    # fills at the open in second 0; the stop goes live in second 1, already through,
    # so it fills at that second's price. Found by this audit: it used to fill at the
    # trigger, booking a 5-point profit on a stop loss.
    bar = Bar(ts=T0, o=ENTRY - 10.0, h=ENTRY - 8.0, l=ENTRY - 20.0, c=ENTRY - 15.0)
    update = broker.step(bar)
    entry, exit_ = update.fills
    assert (entry.reason, entry.price, entry.ts) == (FillReason.ENTRY, ENTRY - 10.0, T0)
    assert exit_.reason is FillReason.STOP_LOSS
    assert exit_.ts > entry.ts
    assert exit_.price <= bar.h < ENTRY - 5.0  # at market, worse than the trigger
    assert [t.exit_price for t in update.trades] == [exit_.price]
