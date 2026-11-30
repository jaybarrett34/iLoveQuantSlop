"""The API's backtest runner: ``Backtester`` wired to the real bar store and engine.

``ilqs.api.services`` builds ``BacktestRunner(settings)``. The engine import is
at module level on purpose: until ``ilqs.strategy.engine`` exists, importing
this module fails and the API keeps its fallback runner.
"""

from __future__ import annotations

from ilqs.core.settings import Settings
from ilqs.data.store import BarStore
from ilqs.sim.backtest import Backtester
from ilqs.strategy.engine import SignalEngine


class BacktestRunner(Backtester):
    """``Backtester`` reading prior sessions from ``BarStore``.

    Args:
        settings: Paths for the bar store.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__(SignalEngine, source=BarStore(settings))
