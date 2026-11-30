"""Fixtures for tests/data: fast columnar synthetic bars (no Pydantic objects)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache

import numpy as np
import pytest

from ilqs.core.models import MNQ
from ilqs.core.seeds import rng
from ilqs.data.frame import BarFrame, datetime_to_ns
from ilqs.data.sessions import NS_PER_MIN

# Sunday 2025-03-09 17:00 CT is the Globex open of trading day Monday 2025-03-10 and
# the first evening after the US switch to daylight time: 22:00 UTC.
GLOBEX_OPEN = datetime(2025, 3, 9, 22, 0, tzinfo=UTC)


@lru_cache(maxsize=32)
def _frame(seed_name: str, n: int, start_ns: int, sd: float) -> BarFrame:
    g = rng("data-frame", seed_name)
    step = MNQ.tick_size
    close = 20000.0 + np.cumsum(np.round(g.normal(0, sd, n) / step) * step)
    opn = np.concatenate(([20000.0], close[:-1]))
    wick_hi = np.round(np.abs(g.normal(0, sd * 0.6, n)) / step) * step
    wick_lo = np.round(np.abs(g.normal(0, sd * 0.6, n)) / step) * step
    ts = start_ns + np.arange(n, dtype=np.int64) * NS_PER_MIN
    return BarFrame(
        ts=ts,
        o=opn,
        h=np.maximum(opn, close) + wick_hi,
        l=np.minimum(opn, close) - wick_lo,
        c=close,
        v=g.integers(1, 500, n).astype(np.float64),
    )


@pytest.fixture(scope="session")
def frame_factory() -> Callable[..., BarFrame]:
    """``frame_factory(seed_name, n, start, sd)``: continuous 1-minute bars as a ``BarFrame``.

    Bars run around the clock from ``start`` (default: the Globex open on the
    first day of daylight time in 2025), so they cross Globex, RTH and post-close
    phases and several trading days. Same arguments, same frame, built once.
    """

    def make(
        seed_name: str = "data", n: int = 3 * 1440, start: datetime = GLOBEX_OPEN, sd: float = 2.0
    ) -> BarFrame:
        return _frame(seed_name, n, datetime_to_ns(start), sd)

    return make
