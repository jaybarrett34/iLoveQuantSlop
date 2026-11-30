"""CME equity-index session calendar: trading day, RTH and Globex phases.

All instants are stored as UTC. Session rules are applied in Central Time via
``ilqs.core.timeutil``. A trading day opens at 17:00 CT on the previous
calendar day and is labelled by the date it closes on (trade-tape convention).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import cached_property

import numpy as np
import numpy.typing as npt
import polars as pl

from ilqs.core.timeutil import CT, to_ct, utc

RTH_OPEN_MIN = 8 * 60 + 30  # 08:30 CT
RTH_CLOSE_MIN = 15 * 60  # 15:00 CT
GLOBEX_OPEN_MIN = 17 * 60  # 17:00 CT, start of the next trading day
OPENING_RANGE_END_MIN = RTH_OPEN_MIN + 15  # first 15 minutes of RTH

PHASE_GLOBEX_PRE = 0
PHASE_RTH = 1
PHASE_POST = 2

NS_PER_MIN = 60_000_000_000
NS_PER_SEC = 1_000_000_000

IntArray = npt.NDArray[np.int64]


def phase_of_minute(minute: int) -> int:
    """Session phase for a CT minute of day (0 Globex before RTH, 1 RTH, 2 after RTH)."""
    if RTH_OPEN_MIN <= minute < RTH_CLOSE_MIN:
        return PHASE_RTH
    if RTH_CLOSE_MIN <= minute < GLOBEX_OPEN_MIN:
        return PHASE_POST
    return PHASE_GLOBEX_PRE


class Session:
    """Session rules for one instant or one trading day.

    Report:
        Defines "the trading day" and regular trading hours (08:30 to 15:00 CT)
        used by every backtest, window sample and feature. Getting this wrong
        mixes overnight and day-session prices, so it is defined once here.
    """

    @staticmethod
    def trading_day(dt: datetime) -> date:
        """The trading day an instant belongs to (17:00 CT rolls to the next day)."""
        ct = to_ct(dt)
        d = ct.date()
        if ct.hour * 60 + ct.minute >= GLOBEX_OPEN_MIN:
            d += timedelta(days=1)
        return d

    @staticmethod
    def is_rth(dt: datetime) -> bool:
        """True from 08:30 (inclusive) to 15:00 (exclusive) Central Time."""
        ct = to_ct(dt)
        return phase_of_minute(ct.hour * 60 + ct.minute) == PHASE_RTH

    @staticmethod
    def rth_bounds(day: date) -> tuple[datetime, datetime]:
        """UTC ``[open, close)`` of the regular session on ``day``."""
        start = datetime.combine(day, time(8, 30), tzinfo=CT)
        end = datetime.combine(day, time(15, 0), tzinfo=CT)
        return utc(start), utc(end)


def session_date_expr(ts: pl.Expr) -> pl.Expr:
    """Polars expression: trading day of a UTC ``Datetime`` column."""
    ct = ts.dt.convert_time_zone("America/Chicago")
    minute = ct.dt.hour().cast(pl.Int32) * 60 + ct.dt.minute().cast(pl.Int32)
    return (
        pl.when(minute >= GLOBEX_OPEN_MIN)
        .then(ct.dt.date() + pl.duration(days=1))
        .otherwise(ct.dt.date())
    )


@dataclass(frozen=True)
class Calendar:
    """Vectorized session facts for an array of bar open times (ns since epoch, UTC).

    Attributes:
        minute_of_day: CT minutes since midnight of each bar's open time.
        session_id: Trading day as a proleptic ordinal (``date.toordinal``).
        phase: 0 Globex before RTH, 1 RTH, 2 after the RTH close.
    """

    minute_of_day: IntArray
    session_id: IntArray
    phase: IntArray

    @classmethod
    def from_timestamps(cls, ts: IntArray) -> Calendar:
        """Build the calendar with one vectorized time-zone conversion."""
        s = pl.Series("ts", ts, dtype=pl.Int64).cast(pl.Datetime("ns", "UTC"))
        df = pl.DataFrame({"ts": s}).select(
            ct=pl.col("ts").dt.convert_time_zone("America/Chicago"),
            session=session_date_expr(pl.col("ts")),
        )
        ct = df["ct"]
        minute = (ct.dt.hour().cast(pl.Int64) * 60 + ct.dt.minute().cast(pl.Int64)).to_numpy()
        # polars dates are days since 1970-01-01; date.toordinal(1970-01-01) == 719163
        session = df["session"].cast(pl.Int64).to_numpy() + 719_163
        phase = np.full(len(ts), PHASE_GLOBEX_PRE, dtype=np.int64)
        phase[(minute >= RTH_OPEN_MIN) & (minute < RTH_CLOSE_MIN)] = PHASE_RTH
        phase[(minute >= RTH_CLOSE_MIN) & (minute < GLOBEX_OPEN_MIN)] = PHASE_POST
        return cls(
            minute_of_day=minute.astype(np.int64),
            session_id=session.astype(np.int64),
            phase=phase,
        )

    def __len__(self) -> int:
        return len(self.minute_of_day)

    @cached_property
    def segment_id(self) -> IntArray:
        """A key that changes at every session or phase boundary (VWAP anchors)."""
        return self.session_id * 4 + self.phase

    def slice(self, start: int, stop: int) -> Calendar:
        """The calendar for bars ``start:stop``."""
        return Calendar(
            minute_of_day=self.minute_of_day[start:stop],
            session_id=self.session_id[start:stop],
            phase=self.phase[start:stop],
        )


def group_starts(keys: IntArray) -> IntArray:
    """Indices where a run of equal consecutive keys begins (always includes 0)."""
    if len(keys) == 0:
        return np.zeros(0, dtype=np.int64)
    change = np.flatnonzero(keys[1:] != keys[:-1]) + 1
    return np.concatenate(([0], change)).astype(np.int64)
