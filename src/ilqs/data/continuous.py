"""Continuous front-month series: front by daily volume, ratio back-adjusted at rolls.

Ported from trade-tape (``tradetape.data.front_month`` and
``tradetape.aggregate.select_front`` / ``roll_factor`` / ``back_adjust``, MIT,
same author). The two bugs documented there are avoided by design:

1. Aggregation keyed on consecutive changes: not used. Selection and
   aggregation are keyed on (trading day, instrument), so interleaved records
   from different contracts cannot open the same slot twice.
2. Roll factor from the median spread over a contract's whole overlapping
   life: not used. The factor is the median ratio of simultaneous closes
   within ``window_days`` trading days of the roll only, because the calendar
   spread converges toward expiry.

Two further changes from trade-tape: days are CME trading days (17:00 CT
boundary) instead of UTC dates, and the front month is monotone (a contract
that has been rolled out of can never become front again), which stops
day-to-day flapping when two contracts trade similar volume near a roll.
When there are no simultaneous prints (the local extract stores only the front
contract), the factor falls back to the adjacent prints across the roll. When
the data has a gap longer than ``max_gap_days`` at a roll, nothing is adjusted:
the series is simply discontinuous there and the roll is recorded as a gap.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import polars as pl

from ilqs.core.models import MNQ, InstrumentSpec
from ilqs.data.sessions import session_date_expr


@dataclass(frozen=True)
class RollEvent:
    """One change of front contract.

    Attributes:
        session_date: First trading day on the new contract.
        ts: First bar of the new contract (UTC).
        from_instrument: Contract rolled out of.
        to_instrument: Contract rolled into.
        factor: Ratio applied to all earlier prices (1.0 when not adjusted).
        method: ``overlap`` (simultaneous prints), ``adjacent`` or ``gap``.
        n_overlap: Number of simultaneous prints used.
    """

    session_date: date
    ts: datetime
    from_instrument: str
    to_instrument: str
    factor: float
    method: str
    n_overlap: int = 0

    def to_json(self) -> dict[str, Any]:
        """JSON-friendly dict."""
        d = asdict(self)
        d["session_date"] = self.session_date.isoformat()
        d["ts"] = self.ts.isoformat()
        return d

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> RollEvent:
        """Inverse of ``to_json``."""
        return cls(
            session_date=date.fromisoformat(d["session_date"]),
            ts=datetime.fromisoformat(d["ts"]),
            from_instrument=d["from_instrument"],
            to_instrument=d["to_instrument"],
            factor=float(d["factor"]),
            method=d["method"],
            n_overlap=int(d.get("n_overlap", 0)),
        )


class FrontMonthSelector:
    """Picks one contract per trading day: the one with the most volume, never backward."""

    def select(self, raw: pl.DataFrame) -> dict[date, str]:
        """Map trading day to front instrument.

        Args:
            raw: Columns ``session`` (Date), ``instrument`` (str), ``v``.

        Returns:
            Trading day to instrument id, monotone in roll order.
        """
        daily = (
            raw.group_by("session", "instrument")
            .agg(pl.col("v").sum().alias("vol"))
            .sort(["session", "vol", "instrument"], descending=[False, True, False])
        )
        out: dict[date, str] = {}
        retired: set[str] = set()
        current: str | None = None
        for (day,), grp in daily.group_by(["session"], maintain_order=True):
            ranked = [str(x) for x in grp["instrument"].to_list()]
            choice = next((ins for ins in ranked if ins not in retired), None)
            if choice is None:
                continue
            if current is not None and choice != current:
                retired.add(current)
            current = choice
            out[day] = choice  # type: ignore[index]
        return out


class ContinuousBuilder:
    """Builds the continuous 1-minute series from raw multi-contract bars.

    Args:
        instrument: Contract spec (tick size for rounding adjusted prices).
        window_days: Calendar days either side of a roll used for the factor.
        max_gap_days: A roll across a longer data gap is not adjusted.

    Report:
        Futures expire every quarter. Gluing contracts together naively puts a
        fake price jump at every roll, which a backtest can mistake for a
        signal. This builder picks the most traded contract each day and
        rescales older prices by the spread measured at the roll, so returns
        are continuous (method credited to trade-tape).
    """

    def __init__(
        self,
        instrument: InstrumentSpec = MNQ,
        window_days: int = 3,
        max_gap_days: float = 4.0,
    ) -> None:
        self.instrument = instrument
        self.window_days = window_days
        self.max_gap_days = max_gap_days
        self.selector = FrontMonthSelector()

    def build(self, raw: pl.DataFrame) -> tuple[pl.DataFrame, list[RollEvent]]:
        """Front-month, back-adjusted bars and the rolls applied.

        Args:
            raw: Columns ``ts`` (UTC Datetime), ``o h l c v``, ``instrument``.

        Returns:
            (frame with ``ts o h l c v instrument factor``, rolls oldest first).
        """
        raw = raw.with_columns(session=session_date_expr(pl.col("ts")))
        front = self.selector.select(raw)
        choice = pl.DataFrame(
            {"session": list(front.keys()), "instrument": list(front.values())},
            schema={"session": pl.Date, "instrument": pl.Utf8},
        )
        bars = raw.join(choice, on=["session", "instrument"], how="inner").sort("ts")
        bars = bars.unique(subset="ts", keep="first", maintain_order=True)
        rolls = self._rolls(raw, bars)
        return self._apply(bars, rolls), rolls

    def _rolls(self, raw: pl.DataFrame, bars: pl.DataFrame) -> list[RollEvent]:
        ins = bars["instrument"].to_list()
        ts = bars["ts"].to_list()
        sess = bars["session"].to_list()
        out: list[RollEvent] = []
        for i in range(1, len(ins)):
            if ins[i] == ins[i - 1]:
                continue
            gap_days = (ts[i] - ts[i - 1]).total_seconds() / 86_400.0
            if gap_days > self.max_gap_days:
                out.append(RollEvent(sess[i], ts[i], ins[i - 1], ins[i], 1.0, "gap"))
                continue
            factor, n = self._overlap_factor(raw, ins[i - 1], ins[i], sess[i])
            if factor is not None:
                out.append(RollEvent(sess[i], ts[i], ins[i - 1], ins[i], factor, "overlap", n))
                continue
            prev_c = float(bars["c"][i - 1])
            new_o = float(bars["o"][i])
            factor = new_o / prev_c if prev_c > 0 else 1.0
            out.append(RollEvent(sess[i], ts[i], ins[i - 1], ins[i], factor, "adjacent"))
        return out

    def _overlap_factor(
        self, raw: pl.DataFrame, old: str, new: str, day: date
    ) -> tuple[float | None, int]:
        lo = day - timedelta(days=self.window_days)
        hi = day + timedelta(days=self.window_days)
        near = raw.filter(pl.col("session").is_between(lo, hi))
        a = near.filter(pl.col("instrument") == old).select("ts", pl.col("c").alias("c_old"))
        b = near.filter(pl.col("instrument") == new).select("ts", pl.col("c").alias("c_new"))
        both = a.join(b, on="ts", how="inner").filter(pl.col("c_old") > 0)
        if both.height == 0:
            return None, 0
        ratio = (both["c_new"] / both["c_old"]).median()
        return float(ratio), both.height  # type: ignore[arg-type]

    def _apply(self, bars: pl.DataFrame, rolls: list[RollEvent]) -> pl.DataFrame:
        """Scale every bar by the product of later roll factors, then round to tick.

        The product stops at the first later ``gap`` roll: prices on the far side
        of a data gap are a separate segment, so a roll measured after the gap
        never rescales history before it.
        """
        if not rolls:
            return bars.with_columns(factor=pl.lit(1.0)).drop("session")
        suffix = np.ones(len(rolls) + 1, dtype=np.float64)
        for j in range(len(rolls) - 1, -1, -1):
            later = 1.0 if rolls[j].method == "gap" else suffix[j + 1]
            suffix[j] = rolls[j].factor * later
        roll_ts = pl.Series([r.ts for r in rolls]).cast(bars["ts"].dtype).to_numpy()
        seg = np.searchsorted(roll_ts, bars["ts"].to_numpy(), side="right")
        f = suffix[seg]
        tick = self.instrument.tick_size
        cols = {k: np.round(bars[k].to_numpy() * f / tick) * tick for k in ("o", "h", "l", "c")}
        return bars.with_columns(
            *(pl.Series(k, v) for k, v in cols.items()), pl.Series("factor", f)
        ).drop("session")
