"""Simulated price path inside one 1-minute bar.

A 1-minute bar only says where price opened, closed and how far it went each
way. To decide which of two resting orders filled first, and to stamp a fill to
the second, the simulator draws a plausible path inside the bar. The path is
SIMULATED: it is one seeded guess consistent with the bar's OHLC, never real
tick data.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import pairwise

import numpy as np
import numpy.typing as npt

from ilqs.core.models import Bar
from ilqs.core.seeds import rng

FloatArray = npt.NDArray[np.float64]

SECONDS_PER_BAR = 60
_NOISE_SHARE = 0.35  # bridge noise as a share of the bar range, per sqrt(bar)


class IntrabarPath:
    """Seeded Brownian bridge from open to close that touches high and low.

    The path has one point per second (60 points for a 1-minute bar). Point 0
    is the open, point 59 the close; the high and the low are each hit at one
    interior second, in an order drawn at random with odds that favour the
    shorter route (open near the high usually tags the high first). Between
    those four anchors the path is a Brownian bridge, clipped to the bar's
    range so it never leaves ``[low, high]``.

    The draw depends only on ``(seed, index)`` and the bar itself, so the same
    run always produces the same fills.

    Args:
        seed: Run seed.
        points: Samples per bar (one per second by default).

    Report:
        Simulation (backtesting). Decides the order of a take profit and a stop
        that both sit inside one bar, and gives each simulated fill a
        timestamp to the second. Labeled "simulated" wherever it is shown.
    """

    simulated = True

    def __init__(self, seed: int, points: int = SECONDS_PER_BAR) -> None:
        if points < 4:
            raise ValueError("points must be >= 4")
        self.seed = seed
        self.points = points
        self._last: tuple[tuple[int, float, float, float, float], FloatArray] | None = None

    def prices(self, bar: Bar, index: int) -> FloatArray:
        """The simulated per-second prices for ``bar`` at position ``index`` in its run.

        Args:
            bar: The 1-minute bar.
            index: Position of the bar in its run (part of the seed).

        Returns:
            Array of ``points`` prices, first is ``bar.o``, last is ``bar.c``.
        """
        key = (index, bar.o, bar.h, bar.l, bar.c)
        if self._last is not None and self._last[0] == key:
            return self._last[1]
        path = self._draw(bar, index)
        path.setflags(write=False)
        self._last = (key, path)
        return path

    def timestamp(self, bar: Bar, point: int) -> datetime:
        """Wall time of sample ``point`` inside ``bar``."""
        return bar.ts + timedelta(seconds=point * SECONDS_PER_BAR / self.points)

    def _draw(self, bar: Bar, index: int) -> FloatArray:
        n = self.points
        if bar.h == bar.l:
            return np.full(n, bar.o, dtype=np.float64)
        g = rng("intrabar", self.seed, index)
        up_first = (bar.o - bar.l) + (bar.h - bar.c)  # route length if the low comes first
        down_first = (bar.h - bar.o) + (bar.c - bar.l)  # route length if the high comes first
        p_high_first = up_first / (up_first + down_first) if up_first + down_first > 0 else 0.5
        high_first = bool(g.random() < p_high_first)
        t1, t2 = sorted(int(t) for t in g.choice(np.arange(1, n - 1), size=2, replace=False))
        first, second = (bar.h, bar.l) if high_first else (bar.l, bar.h)
        anchors = ((0, bar.o), (t1, first), (t2, second), (n - 1, bar.c))
        scale = _NOISE_SHARE * (bar.h - bar.l) / np.sqrt(n)
        out = np.empty(n, dtype=np.float64)
        for (ta, pa), (tb, pb) in pairwise(anchors):
            out[ta : tb + 1] = _bridge(g, ta, pa, tb, pb, scale)
        return np.clip(out, bar.l, bar.h)


def _bridge(
    g: np.random.Generator, ta: int, pa: float, tb: int, pb: float, scale: float
) -> FloatArray:
    """Brownian bridge sampled at integer times ``ta..tb`` with fixed endpoints."""
    steps = tb - ta
    t = np.arange(steps + 1, dtype=np.float64)
    walk = np.concatenate(([0.0], np.cumsum(g.normal(0.0, scale, steps))))
    frac = t / steps
    out: FloatArray = pa + (pb - pa) * frac + walk - frac * walk[-1]
    return out
