"""Session rules: RTH 08:30 to 15:00 CT across DST, trading day rolls at 17:00 CT."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ilqs.data.frame import datetime_to_ns
from ilqs.data.sessions import PHASE_GLOBEX_PRE, PHASE_POST, PHASE_RTH, Calendar, Session


@pytest.mark.parametrize(
    ("day", "open_utc", "close_utc"),
    [
        # CST (UTC-6) before the 2025-03-09 switch, CDT (UTC-5) after it.
        (
            date(2025, 3, 7),
            datetime(2025, 3, 7, 14, 30, tzinfo=UTC),
            datetime(2025, 3, 7, 21, 0, tzinfo=UTC),
        ),
        (
            date(2025, 3, 10),
            datetime(2025, 3, 10, 13, 30, tzinfo=UTC),
            datetime(2025, 3, 10, 20, 0, tzinfo=UTC),
        ),
        # Back to CST after 2025-11-02.
        (
            date(2025, 10, 31),
            datetime(2025, 10, 31, 13, 30, tzinfo=UTC),
            datetime(2025, 10, 31, 20, 0, tzinfo=UTC),
        ),
        (
            date(2025, 11, 3),
            datetime(2025, 11, 3, 14, 30, tzinfo=UTC),
            datetime(2025, 11, 3, 21, 0, tzinfo=UTC),
        ),
    ],
)
def test_rth_bounds_follow_daylight_saving(
    day: date, open_utc: datetime, close_utc: datetime
) -> None:
    assert Session.rth_bounds(day) == (open_utc, close_utc)


def test_rth_is_open_inclusive_and_close_exclusive_on_both_sides_of_dst() -> None:
    one = timedelta(minutes=1)
    for day in (date(2025, 3, 7), date(2025, 3, 10)):
        start, end = Session.rth_bounds(day)
        assert Session.is_rth(start)
        assert not Session.is_rth(start - one)
        assert Session.is_rth(end - one)
        assert not Session.is_rth(end)


def test_trading_day_rolls_at_1700_ct() -> None:
    # 2025-03-10 16:59 CDT is 21:59 UTC; 17:00 CDT belongs to Tuesday's trading day.
    assert Session.trading_day(datetime(2025, 3, 10, 21, 59, tzinfo=UTC)) == date(2025, 3, 10)
    assert Session.trading_day(datetime(2025, 3, 10, 22, 0, tzinfo=UTC)) == date(2025, 3, 11)
    # Sunday evening Globex (CST, UTC-6) is Monday's trading day.
    assert Session.trading_day(datetime(2025, 3, 2, 23, 0, tzinfo=UTC)) == date(2025, 3, 3)


@settings(max_examples=200, deadline=None, database=None)
@given(
    st.datetimes(
        min_value=datetime(2021, 1, 1), max_value=datetime(2026, 12, 31), timezones=st.just(UTC)
    )
)
def test_vectorized_calendar_agrees_with_scalar_rules(dt: datetime) -> None:
    dt = dt.replace(second=0, microsecond=0)
    cal = Calendar.from_timestamps(np.array([datetime_to_ns(dt)], dtype=np.int64))
    assert (cal.phase[0] == PHASE_RTH) == Session.is_rth(dt)
    assert date.fromordinal(int(cal.session_id[0])) == Session.trading_day(dt)


def test_calendar_phases_over_one_cdt_day() -> None:
    # 2025-03-10 in CDT: 13:29 UTC Globex, 13:30 RTH, 20:00 post-close, 22:00 next Globex.
    stamps = [
        datetime(2025, 3, 10, 13, 29, tzinfo=UTC),
        datetime(2025, 3, 10, 13, 30, tzinfo=UTC),
        datetime(2025, 3, 10, 20, 0, tzinfo=UTC),
        datetime(2025, 3, 10, 22, 0, tzinfo=UTC),
    ]
    cal = Calendar.from_timestamps(np.array([datetime_to_ns(s) for s in stamps], dtype=np.int64))
    assert cal.phase.tolist() == [PHASE_GLOBEX_PRE, PHASE_RTH, PHASE_POST, PHASE_GLOBEX_PRE]
    assert cal.minute_of_day.tolist() == [8 * 60 + 29, 8 * 60 + 30, 15 * 60, 17 * 60]
    days = [date.fromordinal(int(s)) for s in cal.session_id]
    assert days == [date(2025, 3, 10)] * 3 + [date(2025, 3, 11)]
