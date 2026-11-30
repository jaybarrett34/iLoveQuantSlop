"""Fixtures for tests/sim."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sim_helpers import EntrySignal, ListEngine

from ilqs.sim.backtest import Backtester


@pytest.fixture
def backtester_for() -> Callable[[list[EntrySignal]], Backtester]:
    """``backtester_for(signals)``: a Backtester whose engine returns ``signals``."""

    def make(signals: list[EntrySignal]) -> Backtester:
        return Backtester(lambda spec: ListEngine(signals))

    return make
