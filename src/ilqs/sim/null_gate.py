"""Shuffled-entry null gate: could random entry times have done as well?

Port of the trade-tape idea. Keep everything about a strategy's trades except
its timing: the same number of trades, the same sides and the same stop and
target distances, but entered at random minutes of the same bars. Repeat many
times. If random timing matches the real average P&L often, the strategy's
entries carry no edge.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ilqs.core.models import MNQ, Bar, BracketOrder, Frozen, InstrumentSpec, Side, Trade
from ilqs.core.seeds import rng
from ilqs.data.frame import BarFrame, IntArray
from ilqs.sim.fills import FillModel
from ilqs.sim.intrabar import IntrabarPath


class BracketTemplate(Frozen):
    """A bracket with its prices replaced by distances from the entry.

    Attributes:
        side: Entry side.
        qty: Contracts.
        stop_offset: Points from entry to stop (positive).
        target_offset: Points from entry to target (positive).
    """

    side: Side
    qty: int
    stop_offset: float
    target_offset: float

    @classmethod
    def from_order(cls, order: BracketOrder) -> BracketTemplate:
        """Distances of ``order``'s legs from its limit price."""
        if order.price is None:
            raise ValueError("template needs a priced entry")
        return cls(
            side=order.side,
            qty=order.qty,
            stop_offset=abs(order.price - order.stop_loss),
            target_offset=abs(order.take_profit - order.price),
        )


class NullResult(Frozen):
    """Outcome of the null gate.

    Attributes:
        observed_ticks: Mean net P&L per trade of the real trades, in ticks.
        null_mean_ticks: Mean of the shuffled means.
        p_value: Share of shuffles at least as good as the real trades (add-one corrected).
        shuffles: Number of shuffles.
        trades: Trades per shuffle.
    """

    observed_ticks: float
    null_mean_ticks: float
    p_value: float
    shuffles: int
    trades: int


class NullGate:
    """Shuffled-entry null distribution for a strategy's mean P&L per trade.

    Each shuffle enters every template at the open of a uniformly drawn
    1-minute bar that has at least one later bar in the same session, then
    exits by the same fill model (OCO stop and target on the intrabar path),
    or at the session's last close. The p-value is
    ``(1 + #{null mean >= observed}) / (1 + shuffles)``.

    Args:
        shuffles: Null draws.
        instrument: Contract spec (tick size and cost).

    Report:
        Significance test for backtests (M4). A strategy only passes the gate
        when its real entries beat random entries with the same risk shape,
        net of the same costs. Feeds ``BacktestStats.null_p_value``.
    """

    def __init__(self, shuffles: int = 200, instrument: InstrumentSpec = MNQ) -> None:
        if shuffles < 1:
            raise ValueError("shuffles must be >= 1")
        self.shuffles = shuffles
        self.instrument = instrument

    def test(
        self,
        trades: Sequence[Trade],
        templates: Sequence[BracketTemplate],
        bars: Sequence[Bar],
        seed: int,
    ) -> NullResult:
        """Compare real trades against shuffled entries on the same bars.

        Args:
            trades: The strategy's closed trades.
            templates: One bracket shape per trade (sides and distances).
            bars: The 1-minute bars the strategy ran on.
            seed: Seed for the shuffles and the intrabar path.

        Returns:
            Observed and null means and the p-value.
        """
        if not trades or not templates:
            raise ValueError("null gate needs at least one trade")
        session_end = _session_last_index(bars)
        eligible = np.flatnonzero(session_end > np.arange(len(bars)))
        if eligible.size == 0:
            raise ValueError("no bar has a later bar in its session")
        fills = FillModel(IntrabarPath(seed), self.instrument)
        observed = float(np.mean([t.pnl_ticks for t in trades]))
        means = np.empty(self.shuffles, dtype=np.float64)
        for s in range(self.shuffles):
            g = rng("null_gate", seed, s)
            picks = g.choice(eligible, size=len(templates), replace=True)
            means[s] = np.mean(
                [
                    self._simulate(fills, t, bars, int(k), int(session_end[k]))
                    for t, k in zip(templates, picks, strict=True)
                ]
            )
        at_least = int((means >= observed).sum())
        return NullResult(
            observed_ticks=observed,
            null_mean_ticks=float(means.mean()),
            p_value=(1 + at_least) / (1 + self.shuffles),
            shuffles=self.shuffles,
            trades=len(templates),
        )

    def _simulate(
        self, fills: FillModel, t: BracketTemplate, bars: Sequence[Bar], k: int, last: int
    ) -> float:
        """Net ticks of ``t`` entered at the open of bar ``k``, held until bar ``last`` at most."""
        spec = self.instrument
        sign = t.side.sign
        entry = spec.round_to_tick(bars[k].o)
        stop = spec.round_to_tick(entry - sign * t.stop_offset)
        target = spec.round_to_tick(entry + sign * t.target_offset)
        exit_price = spec.round_to_tick(bars[last].c)
        for j in range(k, last + 1):
            hit = fills.bracket_exit(t.side, stop, target, bars[j], j, start=1 if j == k else 0)
            if hit is not None:
                exit_price = hit[0].price
                break
        return sign * (exit_price - entry) / spec.tick_size - spec.cost_ticks_round_turn


def _session_last_index(bars: Sequence[Bar]) -> IntArray:
    """For each bar, the index of the last bar of its trading session."""
    if not bars:
        return np.zeros(0, dtype=np.int64)
    sid = BarFrame.from_bars(bars).calendar.session_id
    n = len(sid)
    breaks = np.flatnonzero(np.diff(sid) != 0)
    ends = np.append(breaks, n - 1)
    group = np.concatenate(([0], np.cumsum(np.diff(sid) != 0)))
    return ends[group].astype(np.int64)
