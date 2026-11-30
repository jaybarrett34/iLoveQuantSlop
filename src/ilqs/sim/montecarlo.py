"""Monte Carlo sessions: run a strategy on many synthetic days.

Two generators of 1-minute sessions:

- ``random_walk``: driftless, Gaussian per-second steps whose per-minute
  volatility comes from a real session's 1-minute close-to-close changes, or
  from a parameter. A strategy with no edge should lose about the cost per
  trade here.
- ``block_bootstrap``: chains randomly drawn 30-minute blocks of a real
  session's bars (their gaps, ranges and closes, relative to the open), which
  keeps the real intraday volatility clustering and bar shapes.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Literal

import numpy as np
import numpy.typing as npt

from ilqs.core.models import (
    MNQ,
    BacktestResult,
    Bar,
    InstrumentSpec,
    MonteCarloSummary,
    StrategySpec,
)
from ilqs.core.seeds import rng, stable_seed
from ilqs.data.sessions import Session

if TYPE_CHECKING:
    from ilqs.sim.backtest import Backtester, BacktestRun

FloatArray = npt.NDArray[np.float64]
Generator = Literal["random_walk", "block_bootstrap"]

RTH_BARS = 390
BLOCK_BARS = 30
DEFAULT_START = Session.rth_bounds(date(2025, 3, 14))[0]
DEFAULT_PRICE = 20_000.0


def session_sigma(base: Sequence[Bar]) -> float:
    """Standard deviation of 1-minute close-to-close changes, in points."""
    closes = np.array([b.c for b in base], dtype=np.float64)
    if closes.size < 3:
        raise ValueError("need at least 3 bars to estimate volatility")
    return float(np.std(np.diff(closes), ddof=1))


def _to_bars(
    o: FloatArray,
    h: FloatArray,
    lo: FloatArray,
    c: FloatArray,
    start: datetime,
    spec: InstrumentSpec,
) -> list[Bar]:
    tick = spec.tick_size

    def r(a: FloatArray) -> FloatArray:
        return np.round(np.round(a / tick) * tick, 10)

    o, c = r(o), r(c)
    h = np.maximum(r(h), np.maximum(o, c))
    lo = np.minimum(r(lo), np.minimum(o, c))
    return [
        Bar(
            ts=start + timedelta(minutes=i),
            o=float(o[i]),
            h=float(h[i]),
            l=float(lo[i]),
            c=float(c[i]),
            v=0.0,
        )
        for i in range(len(o))
    ]


def random_walk(
    g: np.random.Generator,
    *,
    sigma: float | None = None,
    base: Sequence[Bar] | None = None,
    n: int = RTH_BARS,
    start: datetime = DEFAULT_START,
    start_price: float = DEFAULT_PRICE,
    spec: InstrumentSpec = MNQ,
) -> list[Bar]:
    """A driftless random-walk session of 1-minute bars.

    Args:
        g: Random generator.
        sigma: Points per minute; wins over ``base``.
        base: Real session to take the volatility from.
        n: Bars.
        start: Open time of the first bar.
        start_price: First open.
        spec: Tick grid.

    Returns:
        ``n`` bars; each open equals the previous close.
    """
    if sigma is None:
        if not base:
            raise ValueError("random_walk needs sigma or a base session")
        sigma = session_sigma(base)
    seconds = 60
    steps = g.normal(0.0, sigma / np.sqrt(seconds), size=(n, seconds))
    path = start_price + np.cumsum(steps.ravel()).reshape(n, seconds)
    path = np.round(path / spec.tick_size) * spec.tick_size
    c = path[:, -1]
    o = np.concatenate(([start_price], c[:-1]))
    return _to_bars(o, path.max(axis=1), path.min(axis=1), c, start, spec)


def block_bootstrap(
    g: np.random.Generator,
    base: Sequence[Bar],
    *,
    n: int = RTH_BARS,
    block: int = BLOCK_BARS,
    start: datetime = DEFAULT_START,
    start_price: float | None = None,
    spec: InstrumentSpec = MNQ,
) -> list[Bar]:
    """A session built from randomly drawn blocks of a real session's bars.

    Each bar is kept as its shape relative to its own open (gap from the
    previous close, distance to high, low and close), then blocks of
    ``block`` consecutive bars are drawn with replacement and chained.

    Args:
        g: Random generator.
        base: Real 1-minute bars, at least ``block`` long.
        n: Bars to produce.
        block: Bars per block (30 minutes by default).
        start: Open time of the first bar.
        start_price: First reference close; defaults to the base's first open.
        spec: Tick grid.

    Returns:
        ``n`` bars.
    """
    if len(base) < block:
        raise ValueError(f"block_bootstrap needs at least {block} base bars")
    o = np.array([b.o for b in base])
    h = np.array([b.h for b in base])
    lo = np.array([b.l for b in base])
    c = np.array([b.c for b in base])
    gap = np.concatenate(([0.0], o[1:] - c[:-1]))
    shape = np.stack([gap, h - o, o - lo, c - o], axis=1)
    starts = g.integers(0, len(base) - block + 1, size=-(-n // block))
    rows = np.concatenate([shape[s : s + block] for s in starts])[:n]
    p0 = float(base[0].o) if start_price is None else start_price
    close = p0 + np.cumsum(rows[:, 0] + rows[:, 3])
    open_ = close - rows[:, 3]
    return _to_bars(open_, open_ + rows[:, 1], open_ - rows[:, 2], close, start, spec)


class MonteCarlo:
    """Run a strategy on ``runs`` synthetic sessions and summarize.

    Session ``r`` of seed ``s`` depends only on ``(s, generator, r)``, so a run
    is deterministic for its seed and any single session can be replayed.
    Session 0 is kept, with its full event stream, for display.

    Args:
        backtester: Runs each session.
        generator: ``random_walk`` or ``block_bootstrap``.
        base: Real session for volatility or blocks.
        sigma: Points per minute for ``random_walk`` (wins over ``base``).
        n_bars: Bars per session.
        start: Open time of each session.

    Report:
        Monte Carlo baseline (M4). Shows what a strategy earns when the market
        has no structure (random walk) or only real volatility structure
        (bootstrap), so a backtest result can be read against luck and cost.
        Feeds ``MonteCarloSummary`` and the Monte Carlo summary card.
    """

    def __init__(
        self,
        backtester: Backtester,
        *,
        generator: Generator = "random_walk",
        base: Sequence[Bar] | None = None,
        sigma: float | None = None,
        n_bars: int = RTH_BARS,
        start: datetime = DEFAULT_START,
    ) -> None:
        if generator == "block_bootstrap" and not base:
            raise ValueError("block_bootstrap needs a base session")
        if generator == "random_walk" and sigma is None and not base:
            raise ValueError("random_walk needs sigma or a base session")
        self.backtester = backtester
        self.generator: Generator = generator
        self.base = list(base) if base else None
        self.sigma = sigma
        self.n_bars = n_bars
        self.start = start

    def session(self, seed: int, r: int) -> list[Bar]:
        """Synthetic session ``r`` for ``seed``."""
        g = rng("montecarlo", seed, self.generator, r)
        if self.generator == "block_bootstrap":
            assert self.base is not None
            return block_bootstrap(g, self.base, n=self.n_bars, start=self.start)
        price = self.base[-1].c if self.base else DEFAULT_PRICE
        return random_walk(
            g, sigma=self.sigma, base=self.base, n=self.n_bars, start=self.start, start_price=price
        )

    def run_all(self, spec: StrategySpec, runs: int = 100, seed: int = 0) -> list[BacktestRun]:
        """Every session's run; only run 0 records its event steps."""
        if runs < 1:
            raise ValueError("runs must be >= 1")
        return [
            self.backtester.run(
                spec,
                self.session(seed, r),
                stable_seed("mc-intrabar", seed, r),
                mode="monte_carlo",
                record=r == 0,
            )
            for r in range(runs)
        ]

    def run(self, spec: StrategySpec, runs: int = 100, seed: int = 0) -> MonteCarloSummary:
        """Summary over ``runs`` sessions, with run 0 kept for display."""
        return self.run_with_steps(spec, runs, seed)[1]

    def run_with_steps(
        self, spec: StrategySpec, runs: int, seed: int
    ) -> tuple[BacktestRun, MonteCarloSummary]:
        """(run 0 with its steps, summary)."""
        all_runs = self.run_all(spec, runs, seed)
        return all_runs[0], self.summarize([r.result for r in all_runs], seed)

    def summarize(self, results: Sequence[BacktestResult], seed: int) -> MonteCarloSummary:
        """Pooled win rate and average, and percentiles of per-run net P&L."""
        nets = np.array([r.stats.net_usd for r in results], dtype=np.float64)
        pnl = np.array([t.pnl_usd for r in results for t in r.trades], dtype=np.float64)
        p5, p50, p95 = (float(x) for x in np.percentile(nets, [5, 50, 95]))
        return MonteCarloSummary(
            runs=len(results),
            seed=seed,
            generator=self.generator,
            trades=int(pnl.size),
            win_rate=float((pnl > 0).mean()) if pnl.size else 0.0,
            avg_usd=float(pnl.mean()) if pnl.size else 0.0,
            p5_run_usd=p5,
            p50_run_usd=p50,
            p95_run_usd=p95,
            shown_run=results[0],
        )
