"""Decision windows for the LLM study, and their outcome labels kept apart.

A ``Window`` holds bars up to and including its end bar and the features at
that bar. A ``WindowLabel`` is computed from bars strictly after the end bar.
The two are returned as separate lists so prompt builders never receive a
label object.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

import numpy as np

from ilqs.core.models import MNQ, Direction, InstrumentSpec, Window, WindowLabel
from ilqs.core.seeds import rng
from ilqs.data.features import FeatureEngine, FeatureSet
from ilqs.data.frame import BarFrame, FloatArray, IntArray, ns_to_datetime
from ilqs.data.sessions import NS_PER_MIN, PHASE_RTH

SplitName = Literal["dev", "holdout", "post_cutoff"]

TIME_BUCKETS: tuple[tuple[str, int, int], ...] = (
    ("open", 8 * 60 + 30, 10 * 60),
    ("midday", 10 * 60, 13 * 60),
    ("close", 13 * 60, 15 * 60),
)


def split_of(day: date) -> SplitName:
    """Study split for a trading day: dev 2021 to 2024, holdout 2025, post_cutoff 2026+."""
    if day.year <= 2024:
        return "dev"
    if day.year == 2025:
        return "holdout"
    return "post_cutoff"


def time_bucket(minute_of_day: int) -> int:
    """Index into ``TIME_BUCKETS`` for an RTH CT minute, or -1 outside RTH."""
    for k, (_, lo, hi) in enumerate(TIME_BUCKETS):
        if lo <= minute_of_day < hi:
            return k
    return -1


@dataclass(frozen=True)
class WindowSet:
    """Sampled windows and their labels, aligned by ``window_id`` (same order)."""

    windows: list[Window]
    labels: list[WindowLabel]


class Labeler:
    """Outcome of a decision at bar ``i``, from bars strictly after ``i``.

    Args:
        horizon_minutes: Bars ahead for the direction label.
        instrument: Cost source (round-turn cost in points).
        vol_minutes: Bars ahead for realized volatility.
    """

    def __init__(
        self, horizon_minutes: int = 30, instrument: InstrumentSpec = MNQ, vol_minutes: int = 60
    ) -> None:
        self.horizon = horizon_minutes
        self.instrument = instrument
        self.vol_minutes = vol_minutes

    @property
    def cost_points(self) -> float:
        """Round-turn cost in index points."""
        return self.instrument.cost_ticks_round_turn * self.instrument.tick_size

    def direction(self, move_points: float) -> Direction:
        """UP or DOWN only if the move beats the round-turn cost, else FLAT."""
        if move_points > self.cost_points:
            return Direction.UP
        if move_points < -self.cost_points:
            return Direction.DOWN
        return Direction.FLAT

    def label(self, frame: BarFrame, i: int, window_id: str) -> WindowLabel:
        """Label for a window ending at bar ``i`` (requires ``i + horizon`` to exist)."""
        move = float(frame.c[i + self.horizon] - frame.c[i])
        return WindowLabel(
            window_id=window_id,
            horizon_minutes=self.horizon,
            direction=self.direction(move),
            move_points=move,
            realized_vol_next_hour=self.realized_vol(frame, i),
        )

    def realized_vol(self, frame: BarFrame, i: int) -> float | None:
        """sqrt of summed squared 1-minute log returns over the next ``vol_minutes`` bars."""
        j = i + self.vol_minutes
        if j >= len(frame) or frame.ts[j] - frame.ts[i] != self.vol_minutes * NS_PER_MIN:
            return None
        r = np.diff(np.log(frame.c[i : j + 1]))
        return float(np.sqrt(np.sum(r * r)))


class WindowSampler:
    """Stratified, seeded sample of decision points over a 1-minute frame.

    Candidates are RTH bars with ``lookback`` bars of history and a full,
    gap-free horizon inside the same session. Strata are year x time-of-day
    bucket (open, midday, close) x volatility tercile, where volatility is the
    trailing ``vol_lookback`` minute realized volatility (backward only) and
    tercile cut points are computed per year. The sample takes an equal quota
    from each stratum (all of it if a stratum is smaller).

    Args:
        frame: 1-minute bars.
        lookback: Bars shown in a window (end bar included).
        labeler: Outcome labeler (horizon, cost).
        vol_lookback: Minutes of trailing volatility for the tercile.
        features: Feature engine; defaults to ``FeatureEngine()``.

    Report:
        Chooses the market moments the LLM is asked about. Stratifying by year,
        time of day and volatility keeps the sample from being dominated by one
        regime. The answer key (``WindowLabel``) is built separately from bars
        after the window, so the model can never be shown it. Splits: dev 2021
        to 2024, holdout 2025, post-cutoff 2026.
    """

    def __init__(
        self,
        frame: BarFrame,
        *,
        lookback: int = 120,
        labeler: Labeler | None = None,
        vol_lookback: int = 60,
        features: FeatureEngine | None = None,
    ) -> None:
        self.frame = frame
        self.lookback = lookback
        self.labeler = labeler or Labeler()
        self.vol_lookback = vol_lookback
        self._features: FeatureSet = (features or FeatureEngine()).compute(frame)

    # ── single windows ──────────────────────────────────────────────────────

    def window_id(self, i: int) -> str:
        """Stable id from the end bar's time."""
        return f"MNQ-{ns_to_datetime(int(self.frame.ts[i])):%Y%m%dT%H%M}"

    def window_at(self, i: int) -> Window:
        """The window ending at bar ``i`` (bars ``i - lookback + 1 .. i``)."""
        start = max(0, i - self.lookback + 1)
        day = date.fromordinal(int(self.frame.calendar.session_id[i]))
        return Window(
            window_id=self.window_id(i),
            end=ns_to_datetime(int(self.frame.ts[i])),
            bars=tuple(self.frame.to_bars(start, i + 1)),
            features=self._features.at(i),
            split=split_of(day),
        )

    def label_at(self, i: int) -> WindowLabel:
        """The label for the window ending at bar ``i``."""
        return self.labeler.label(self.frame, i, self.window_id(i))

    # ── candidates and strata ───────────────────────────────────────────────

    def candidates(self) -> IntArray:
        """End indices eligible for sampling."""
        f, cal, h = self.frame, self.frame.calendar, self.labeler.horizon
        n = len(f)
        idx = np.arange(n)
        ok = (cal.phase == PHASE_RTH) & (idx >= self.lookback - 1) & (idx + h < n)
        j = np.clip(idx + h, 0, max(n - 1, 0))
        ok &= f.ts[j] - f.ts == h * NS_PER_MIN
        ok &= cal.session_id[j] == cal.session_id
        ok &= cal.phase[j] == PHASE_RTH
        ok &= idx >= self.vol_lookback
        return np.flatnonzero(ok).astype(np.int64)

    def trailing_vol(self) -> FloatArray:
        """Trailing realized volatility of 1-minute log returns (bars ``i-k+1..i``)."""
        r = self._features["ret1"]
        r2 = np.where(np.isfinite(r), r * r, 0.0)
        cs = np.concatenate(([0.0], np.cumsum(r2)))
        k = self.vol_lookback
        out = np.full(len(r), np.nan)
        if len(r) > k:
            out[k:] = np.sqrt(cs[k + 1 :] - cs[1 : len(r) - k + 1])
        return out

    def strata(self, cand: IntArray) -> list[tuple[int, int, int]]:
        """(year, time bucket, vol tercile) for each candidate index."""
        cal = self.frame.calendar
        sess = cal.session_id[cand]
        uniq, inv = np.unique(sess, return_inverse=True)
        years = np.array([date.fromordinal(int(s)).year for s in uniq], dtype=np.int64)[inv]
        edges = np.array([lo for _, lo, _ in TIME_BUCKETS[1:]])
        buckets = np.searchsorted(edges, cal.minute_of_day[cand], side="right")
        vol = self.trailing_vol()[cand]
        terc = np.zeros(len(cand), dtype=np.int64)
        for y in np.unique(years):
            m = years == y
            q1, q2 = np.quantile(vol[m], [1 / 3, 2 / 3])
            terc[m] = np.where(vol[m] <= q1, 0, np.where(vol[m] <= q2, 1, 2))
        return [(int(y), int(b), int(t)) for y, b, t in zip(years, buckets, terc, strict=True)]

    # ── sampling ────────────────────────────────────────────────────────────

    def sample_indices(self, n: int, seed: int) -> IntArray:
        """End indices of a stratified sample of about ``n`` windows, sorted by time."""
        cand = self.candidates()
        if len(cand) == 0 or n <= 0:
            return np.zeros(0, dtype=np.int64)
        keys = self.strata(cand)
        groups: dict[tuple[int, int, int], list[int]] = {}
        for c, k in zip(cand.tolist(), keys, strict=True):
            groups.setdefault(k, []).append(c)
        ordered = sorted(groups)
        base, extra = divmod(n, len(ordered))
        picked: list[int] = []
        for rank, key in enumerate(ordered):
            quota = base + (1 if rank < extra else 0)
            pool = np.array(groups[key], dtype=np.int64)
            g = rng("windows", seed, *key)
            take = min(quota, len(pool))
            picked.extend(g.choice(pool, size=take, replace=False).tolist())
        return np.array(sorted(picked), dtype=np.int64)

    def sample(self, n: int, seed: int) -> WindowSet:
        """A stratified sample of windows and, separately, their labels."""
        idx = self.sample_indices(n, seed)
        return self.build(idx)

    def build(self, indices: Sequence[int] | IntArray) -> WindowSet:
        """Windows and labels for explicit end indices."""
        ids = [int(i) for i in indices]
        return WindowSet(
            windows=[self.window_at(i) for i in ids],
            labels=[self.label_at(i) for i in ids],
        )
