"""Continuous contract: front by daily volume, ratio back-adjusted at the roll."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import polars as pl

from ilqs.data.continuous import ContinuousBuilder

# Trading days Mon 2025-03-10 .. Fri 2025-03-14, RTH hours only (13:30 to 20:00 UTC in CDT).
DAYS = [date(2025, 3, 10) + timedelta(days=k) for k in range(5)]
SPREAD = 1.01  # the new contract trades 1 % above the old one


def _rows(
    instrument: str, days: list[date], base: float, vol: float, origin: date = DAYS[0]
) -> list[dict[str, object]]:
    """30 RTH minutes per day; price drifts 4 points per day since ``origin``."""
    rows: list[dict[str, object]] = []
    for d in days:
        d_i = (d - origin).days
        start = datetime(d.year, d.month, d.day, 13, 30, tzinfo=UTC)
        for m in range(30):
            p = base + 4.0 * d_i + 0.25 * m
            rows.append(
                {
                    "ts": start + timedelta(minutes=m),
                    "o": p,
                    "h": p + 1,
                    "l": p - 1,
                    "c": p,
                    "v": vol,
                    "instrument": instrument,
                }
            )
    return rows


def _two_contracts() -> pl.DataFrame:
    """Old contract is front on days 0 to 2, new contract (1 % higher) from day 3."""
    old_hi = _rows("OLD", DAYS[:3], 20000.0, 100.0)
    old_lo = _rows("OLD", DAYS[3:], 20000.0, 5.0)
    new_lo = [
        {
            **r,
            "o": r["o"] * SPREAD,
            "h": r["h"] * SPREAD,
            "l": r["l"] * SPREAD,
            "c": r["c"] * SPREAD,
            "v": 5.0,
            "instrument": "NEW",
        }
        for r in old_hi
    ]
    new_hi = [
        {
            **r,
            "o": r["o"] * SPREAD,
            "h": r["h"] * SPREAD,
            "l": r["l"] * SPREAD,
            "c": r["c"] * SPREAD,
            "v": 100.0,
            "instrument": "NEW",
        }
        for r in old_lo
    ]
    return pl.DataFrame(old_hi + old_lo + new_lo + new_hi).sort("ts")


def test_roll_switches_front_on_the_volume_crossover() -> None:
    frame, rolls = ContinuousBuilder().build(_two_contracts())
    assert len(rolls) == 1
    roll = rolls[0]
    assert (roll.from_instrument, roll.to_instrument, roll.session_date) == ("OLD", "NEW", DAYS[3])
    assert roll.method == "overlap"
    assert abs(roll.factor - SPREAD) < 1e-9
    days = frame["ts"].dt.date().to_list()
    ins = frame["instrument"].to_list()
    assert all((i == "NEW") == (d >= DAYS[3]) for d, i in zip(days, ins, strict=True))
    assert frame["ts"].is_unique().all()


def test_back_adjusted_history_has_no_jump_at_the_roll() -> None:
    frame, _ = ContinuousBuilder().build(_two_contracts())
    c = frame["c"].to_numpy()
    roll_i = int(np.flatnonzero(frame["instrument"].to_numpy() == "NEW")[0])
    # Old prices are rescaled to the new contract, so the overnight step is the
    # synthetic 4-point daily drift times the spread, not the 1 % (about 200 point) gap.
    step = c[roll_i] - c[roll_i - 1]
    assert abs(step - (4.0 - 29 * 0.25) * SPREAD) <= 0.25
    # Adjusted old bars equal raw old bars times the factor, rounded to the tick.
    first_raw = 20000.0
    assert abs(c[0] - first_raw * SPREAD) <= 0.125
    assert np.all(np.mod(c, 0.25) == 0)


def test_front_month_never_flips_back_to_a_retired_contract() -> None:
    raw = _two_contracts()
    # Day 4: the old contract briefly out-trades the new one again.
    bump = (pl.col("instrument") == "OLD") & (pl.col("ts").dt.date() == DAYS[4])
    raw = raw.with_columns(v=pl.when(bump).then(1000.0).otherwise(pl.col("v")))
    frame, rolls = ContinuousBuilder().build(raw)
    assert len(rolls) == 1
    last_day = frame.filter(pl.col("ts").dt.date() == DAYS[4])
    assert set(last_day["instrument"].to_list()) == {"NEW"}


def test_roll_across_a_data_gap_is_not_adjusted_and_stops_older_adjustment() -> None:
    a = _rows("A", DAYS[:2], 20000.0, 100.0)
    later = [d + timedelta(days=28) for d in DAYS[:4]]
    b = _rows("B", later[:2], 30000.0, 100.0, origin=later[0])
    c = _rows("C", later[2:], 30300.0, 100.0, origin=later[0])
    frame, rolls = ContinuousBuilder().build(pl.DataFrame(a + b + c).sort("ts"))
    assert [r.method for r in rolls] == ["gap", "adjacent"]
    assert rolls[0].factor == 1.0
    a_part = frame.filter(pl.col("instrument") == "A")
    # The B->C roll rescales B but must not reach across the gap into A.
    assert a_part["factor"].unique().to_list() == [1.0]
    assert a_part["c"][0] == 20000.0
    assert frame.filter(pl.col("instrument") == "B")["factor"].unique().to_list() != [1.0]
