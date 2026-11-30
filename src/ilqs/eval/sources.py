"""Window sources: where an experiment's (window, label) pairs come from.

Both sources hand a 1-minute ``BarFrame`` to the data package's
``WindowSampler``, so sampling, strata, labels and the no-lookahead split are
the data package's, not a copy. They differ only in where the bars come from:

- ``SyntheticBars`` generates seeded random-walk RTH sessions (smoke runs and
  tests; no data files, no network).
- ``StoreBars`` reads the local Databento and ProjectX extract via ``BarStore``.

Report:
    Sampling for the evaluation. A config's ``sample`` block picks the source,
    the date range and the sample sizes. The extra post-cutoff draw
    (``n_post_cutoff``) guarantees the contamination test a post-cutoff group of
    known size instead of whatever share the stratified sample happens to give.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Protocol

import numpy as np

from ilqs.core.models import MNQ, Window, WindowLabel
from ilqs.core.seeds import rng
from ilqs.core.settings import Settings
from ilqs.data.frame import BarFrame, datetime_to_ns
from ilqs.data.sessions import Session
from ilqs.data.store import BarStore
from ilqs.data.windows import Labeler, WindowSampler
from ilqs.eval.config import SampleSpec

Pair = tuple[Window, WindowLabel]
_RTH_MINUTES = 390
_NS_PER_MIN = 60_000_000_000


class BarSupply(Protocol):
    """Anything that can produce the 1-minute frame for a sample spec."""

    def frame(self, spec: SampleSpec) -> BarFrame:
        """All bars from ``spec.start`` to ``spec.last_day`` inclusive."""
        ...


def trading_days(start: dt.date, end: dt.date) -> list[dt.date]:
    """Weekdays from ``start`` to ``end`` inclusive (holidays are not removed)."""
    n = (end - start).days + 1
    days = (start + dt.timedelta(days=i) for i in range(n))
    return [d for d in days if d.weekday() < 5]


def spread(days: Sequence[dt.date], k: int) -> list[dt.date]:
    """``k`` days chosen evenly across ``days`` (all of them if ``k >= len(days)``)."""
    if k >= len(days):
        return list(days)
    idx = np.linspace(0, len(days) - 1, k).round().astype(int)
    return [days[i] for i in sorted(set(idx.tolist()))]


class SyntheticBars:
    """Seeded random-walk RTH sessions with day-to-day and intraday volatility changes.

    Each session has its own volatility level (lognormal), a U-shaped intraday
    profile, and opens where the last one closed. Prices sit on the MNQ tick grid.

    Args:
        seed: Generator seed; the same seed and spec give the same bars.
        start_price: First open.
        base_sd: Typical 1-minute close-to-close standard deviation in points.
    """

    def __init__(self, seed: int, start_price: float = 20000.0, base_sd: float = 2.5) -> None:
        self.seed = seed
        self.start_price = start_price
        self.base_sd = base_sd

    def _ticks(self, x: np.ndarray) -> np.ndarray:
        return np.round(x / MNQ.tick_size) * MNQ.tick_size

    def frame(self, spec: SampleSpec) -> BarFrame:
        """``spec.synthetic_days`` sessions spread evenly over the spec's whole span."""
        days = spread(trading_days(spec.start, spec.last_day), spec.synthetic_days)
        g = rng("synthetic_bars", self.seed)
        minute = np.arange(_RTH_MINUTES)
        u_shape = 1.0 + 0.8 * ((minute - _RTH_MINUTES / 2) / (_RTH_MINUTES / 2)) ** 2
        cols: dict[str, list[np.ndarray]] = {k: [] for k in ("ts", "o", "h", "l", "c", "v")}
        price = self.start_price
        for day in days:
            open_ns = datetime_to_ns(Session.rth_bounds(day)[0])
            sd = self.base_sd * float(np.exp(g.normal(0.0, 0.4))) * u_shape
            close = self._ticks(price + np.cumsum(g.normal(0.0, sd)))
            opens = np.concatenate(([price], close[:-1]))
            wick = np.abs(g.normal(0.0, 0.6 * sd, size=(2, _RTH_MINUTES)))
            cols["ts"].append(open_ns + minute.astype(np.int64) * _NS_PER_MIN)
            cols["o"].append(opens)
            cols["c"].append(close)
            cols["h"].append(self._ticks(np.maximum(opens, close) + wick[0]))
            cols["l"].append(self._ticks(np.minimum(opens, close) - wick[1]))
            cols["v"].append(g.poisson(200.0 * u_shape).astype(np.float64))
            price = float(close[-1])
        arrays = {k: np.concatenate(v) for k, v in cols.items()}
        return BarFrame(**arrays)


class StoreBars:
    """Bars from the local extract through the data package's ``BarStore``.

    Args:
        settings: Paths to the data and cache folders.
    """

    def __init__(self, settings: Settings) -> None:
        self.store = BarStore(settings)

    def frame(self, spec: SampleSpec) -> BarFrame:
        """Bars from the day before ``spec.start`` to the RTH close on ``spec.last_day``."""
        lo = Session.rth_bounds(spec.start)[0] - dt.timedelta(days=1)
        hi = Session.rth_bounds(spec.last_day)[1]
        return self.store.bar_frame(lo, hi)


class WindowSource:
    """Draws the experiment's (window, label) pool from a bar supply.

    Args:
        bars: Where the 1-minute frame comes from.
    """

    def __init__(self, bars: BarSupply) -> None:
        self.bars = bars

    @staticmethod
    def sampler(frame: BarFrame, spec: SampleSpec) -> WindowSampler:
        """A ``WindowSampler`` over ``frame`` with the spec's horizon and lookback."""
        return WindowSampler(
            frame,
            lookback=spec.lookback_minutes,
            labeler=Labeler(horizon_minutes=spec.horizon_minutes),
        )

    def pairs(self, spec: SampleSpec, seed: int) -> list[Pair]:
        """The stratified sample plus the extra post-cutoff draw, sorted by end time.

        The stratified sample sees only bars up to the RTH close of ``spec.end``.
        The extra draw picks uniformly among eligible windows ending inside the
        post-cutoff range that the stratified sample did not already take.

        Args:
            spec: Sample sizes and ranges.
            seed: Experiment seed.

        Returns:
            Unique (window, label) pairs; fewer than asked when the frame is small.
        """
        full = self.bars.frame(spec)
        cut = int(np.searchsorted(full.ts, datetime_to_ns(Session.rth_bounds(spec.end)[1])))
        main = self.sampler(full.slice(0, cut), spec)
        picked = {int(main.frame.ts[i]) for i in main.sample_indices(spec.n_windows, seed)}
        sampler = self.sampler(full, spec)
        if spec.n_post_cutoff:
            lo = datetime_to_ns(Session.rth_bounds(spec.post_cutoff_start)[0])
            hi = datetime_to_ns(Session.rth_bounds(spec.post_cutoff_end)[1])
            ts = sampler.frame.ts
            cand = [int(i) for i in sampler.candidates() if lo <= ts[i] < hi]
            cand = [i for i in cand if int(ts[i]) not in picked]
            if cand:
                take = min(spec.n_post_cutoff, len(cand))
                extra = rng("post_cutoff", seed).choice(cand, size=take, replace=False)
                picked.update(int(ts[i]) for i in extra)
        index = np.searchsorted(sampler.frame.ts, np.array(sorted(picked), dtype=np.int64))
        ws = sampler.build(index.tolist())
        return list(zip(ws.windows, ws.labels, strict=True))


def window_source(spec: SampleSpec, settings: Settings, seed: int) -> WindowSource:
    """The source a config asks for.

    Args:
        spec: The config's sample block.
        settings: Paths, for the store source.
        seed: Seed for the synthetic generator.

    Returns:
        A ready ``WindowSource``.
    """
    bars: BarSupply = SyntheticBars(seed) if spec.source == "synthetic" else StoreBars(settings)
    return WindowSource(bars)
