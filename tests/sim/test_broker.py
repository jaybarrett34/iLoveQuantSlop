"""SimBroker: OCO brackets, creation-bar rule, idempotency, flattening."""

from __future__ import annotations

from datetime import timedelta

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
