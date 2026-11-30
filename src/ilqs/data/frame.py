"""Columnar bar container shared by features, windows, resampling and the simulator.

``core.models.Bar`` is the cross-boundary contract. Inside data and sim, bars
live in NumPy columns so a Monte Carlo of a hundred sessions does not build a
hundred thousand Pydantic objects. Conversion both ways is explicit.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from functools import cached_property

import numpy as np
import numpy.typing as npt
import polars as pl

from ilqs.core.models import Bar
from ilqs.data.sessions import NS_PER_MIN, Calendar

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]


def ns_to_datetime(ns: int) -> datetime:
    """Aware UTC datetime from integer nanoseconds since the epoch."""
    sec, rem = divmod(int(ns), 1_000_000_000)
    return datetime.fromtimestamp(sec, tz=UTC).replace(microsecond=rem // 1000)


def datetime_to_ns(dt: datetime) -> int:
    """Integer nanoseconds since the epoch for an aware datetime."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    delta = dt - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86_400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000


class BarFrame:
    """OHLCV bars as aligned NumPy arrays, sorted by open time.

    Args:
        ts: Bar open times, ns since epoch, UTC, strictly increasing.
        o: Opens.
        h: Highs.
        l: Lows.
        c: Closes.
        v: Volumes.
        minutes: Bar length in minutes.
        calendar: Precomputed calendar (optional; built lazily otherwise).

    Report:
        The in-memory form of the price data. It exists for speed: a hundred
        simulated sessions run as array arithmetic instead of object loops.
    """

    def __init__(
        self,
        ts: IntArray,
        o: FloatArray,
        h: FloatArray,
        l: FloatArray,  # noqa: E741  (OHLC convention)
        c: FloatArray,
        v: FloatArray,
        minutes: int = 1,
        calendar: Calendar | None = None,
    ) -> None:
        self.ts = np.asarray(ts, dtype=np.int64)
        self.o = np.asarray(o, dtype=np.float64)
        self.h = np.asarray(h, dtype=np.float64)
        self.l = np.asarray(l, dtype=np.float64)
        self.c = np.asarray(c, dtype=np.float64)
        self.v = np.asarray(v, dtype=np.float64)
        self.minutes = minutes
        if calendar is not None:
            if len(calendar) != len(self.ts):
                raise ValueError("calendar length does not match bars")
            self.__dict__["calendar"] = calendar

    # ── construction ────────────────────────────────────────────────────────

    @classmethod
    def empty(cls, minutes: int = 1) -> BarFrame:
        """A frame with no bars."""
        z = np.zeros(0)
        return cls(np.zeros(0, dtype=np.int64), z, z, z, z, z, minutes=minutes)

    @classmethod
    def from_bars(cls, bars: Sequence[Bar], minutes: int = 1) -> BarFrame:
        """Columnar copy of a list of ``Bar`` objects (must be sorted by time)."""
        if not bars:
            return cls.empty(minutes)
        return cls(
            ts=np.array([datetime_to_ns(b.ts) for b in bars], dtype=np.int64),
            o=np.array([b.o for b in bars]),
            h=np.array([b.h for b in bars]),
            l=np.array([b.l for b in bars]),
            c=np.array([b.c for b in bars]),
            v=np.array([b.v for b in bars]),
            minutes=minutes,
        )

    @classmethod
    def from_polars(cls, df: pl.DataFrame, minutes: int = 1) -> BarFrame:
        """From a frame with columns ``ts`` (UTC Datetime), ``o h l c v``."""
        if df.height == 0:
            return cls.empty(minutes)
        ts = df["ts"].cast(pl.Datetime("ns", "UTC")).dt.epoch("ns").to_numpy()
        return cls(
            ts=ts.astype(np.int64),
            o=df["o"].cast(pl.Float64).to_numpy(),
            h=df["h"].cast(pl.Float64).to_numpy(),
            l=df["l"].cast(pl.Float64).to_numpy(),
            c=df["c"].cast(pl.Float64).to_numpy(),
            v=df["v"].cast(pl.Float64).to_numpy(),
            minutes=minutes,
        )

    # ── access ──────────────────────────────────────────────────────────────

    def __len__(self) -> int:
        return len(self.ts)

    @cached_property
    def calendar(self) -> Calendar:
        """Session facts for every bar (CT minute of day, trading day, phase)."""
        return Calendar.from_timestamps(self.ts)

    def bar(self, i: int) -> Bar:
        """Bar ``i`` as a validated ``core.models.Bar``."""
        return Bar(
            ts=ns_to_datetime(int(self.ts[i])),
            o=float(self.o[i]),
            h=float(self.h[i]),
            l=float(self.l[i]),
            c=float(self.c[i]),
            v=float(self.v[i]),
        )

    def to_bars(self, start: int = 0, stop: int | None = None) -> list[Bar]:
        """Bars ``start:stop`` as ``core.models.Bar`` objects."""
        end = len(self) if stop is None else stop
        return [self.bar(i) for i in range(start, end)]

    def slice(self, start: int, stop: int) -> BarFrame:
        """Bars ``start:stop`` (keeps the calendar if it was already built)."""
        cal = self.__dict__.get("calendar")
        return BarFrame(
            self.ts[start:stop],
            self.o[start:stop],
            self.h[start:stop],
            self.l[start:stop],
            self.c[start:stop],
            self.v[start:stop],
            minutes=self.minutes,
            calendar=cal.slice(start, stop) if isinstance(cal, Calendar) else None,
        )

    def index_at_or_after(self, ns: int) -> int:
        """First index whose open time is at or after ``ns``."""
        return int(np.searchsorted(self.ts, ns, side="left"))

    def end_ns(self, i: int) -> int:
        """Close time of bar ``i`` (open plus bar length)."""
        return int(self.ts[i]) + self.minutes * NS_PER_MIN

    def to_polars(self) -> pl.DataFrame:
        """As a Polars frame with a UTC ``ts`` column."""
        return pl.DataFrame(
            {
                "ts": pl.Series(self.ts, dtype=pl.Int64).cast(pl.Datetime("ns", "UTC")),
                "o": self.o,
                "h": self.h,
                "l": self.l,
                "c": self.c,
                "v": self.v,
            }
        )
