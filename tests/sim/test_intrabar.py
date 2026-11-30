"""IntrabarPath: bounds, anchors and determinism."""

from __future__ import annotations

import numpy as np
from hypothesis import given
from hypothesis import strategies as st
from sim_helpers import tick_bar

from ilqs.core.models import Bar
from ilqs.sim.intrabar import IntrabarPath


@given(bar=tick_bar(), seed=st.integers(0, 2**31), index=st.integers(0, 10_000))
def test_bridge_stays_in_range_and_hits_high_and_low(bar: Bar, seed: int, index: int) -> None:
    p = IntrabarPath(seed).prices(bar, index)
    assert len(p) == 60
    assert p.min() == bar.l
    assert p.max() == bar.h
    assert p[0] == bar.o
    assert p[-1] == bar.c


@given(bar=tick_bar(), seed=st.integers(0, 2**31), index=st.integers(0, 10_000))
def test_same_seed_and_index_give_same_path(bar: Bar, seed: int, index: int) -> None:
    a = IntrabarPath(seed).prices(bar, index)
    b = IntrabarPath(seed).prices(bar, index)
    np.testing.assert_array_equal(a, b)


def test_path_depends_on_seed_and_index(bars_factory) -> None:
    bar = max(bars_factory(seed_name="intrabar", n=50), key=lambda b: b.h - b.l)
    base = IntrabarPath(1).prices(bar, 7)
    assert not np.array_equal(base, IntrabarPath(2).prices(bar, 7))
    assert not np.array_equal(base, IntrabarPath(1).prices(bar, 8))


def test_timestamps_are_one_per_second(bars_factory) -> None:
    bar = bars_factory(seed_name="intrabar", n=1)[0]
    path = IntrabarPath(0)
    assert (path.timestamp(bar, 59) - bar.ts).total_seconds() == 59
