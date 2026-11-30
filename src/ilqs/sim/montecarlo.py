"""Monte Carlo sessions: run a strategy on many synthetic days.

Two generators of 1-minute sessions:

- ``random_walk``: driftless, Gaussian per-second steps whose per-minute
  volatility comes from a real session's 1-minute close-to-close changes, or
  from a parameter. A strategy with no edge should lose about the cost per
  trade here.
- ``block_bootstrap``: chains randomly drawn 30-minute blocks of a real
  session's bars (their gaps, ranges and closes, relative to the open), which
  keeps the real intraday volatility clustering and bar shapes.

Each simulated session is preceded by ``warmup_sessions`` synthetic RTH
sessions from the same generator, ending at the session's open price, so
indicators such as ``ema100`` and ``daily_sma20`` are warm at the open. The
warm-up is history only: it is never traded and never streamed.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from functools import lru_cache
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
from ilqs.data.frame import BarFrame, datetime_to_ns
from ilqs.data.sessions import NS_PER_MIN, Session

if TYPE_CHECKING:
    from ilqs.sim.backtest import Backtester, BacktestRun

FloatArray = npt.NDArray[np.float64]
Generator = Literal["random_walk", "block_bootstrap"]
OHLC = tuple[FloatArray, FloatArray, FloatArray, FloatArray]

RTH_BARS = 390
BLOCK_BARS = 30
WARMUP_SESSIONS = 21
"""``daily_sma20`` needs 20 prior RTH sessions; one more keeps ``prior_*`` levels warm."""
DEFAULT_START = Session.rth_bounds(date(2025, 3, 14))[0]
DEFAULT_PRICE = 20_000.0


def session_sigma(base: Sequence[Bar]) -> float:
    """Standard deviation of 1-minute close-to-close changes, in points."""
    closes = np.array([b.c for b in base], dtype=np.float64)
    if closes.size < 3:
        raise ValueError("need at least 3 bars to estimate volatility")
    return float(np.std(np.diff(closes), ddof=1))


def _on_grid(o: FloatArray, h: FloatArray, lo: FloatArray, c: FloatArray, tick: float) -> OHLC:
    """Tick-rounded OHLC with high and low widened to contain open and close."""

    def r(a: FloatArray) -> FloatArray:
        return np.round(np.round(a / tick) * tick, 10)

    o, c = r(o), r(c)
    return o, np.maximum(r(h), np.maximum(o, c)), np.minimum(r(lo), np.minimum(o, c)), c


def _to_bars(ohlc: OHLC, start: datetime, spec: InstrumentSpec) -> list[Bar]:
    o, h, lo, c = _on_grid(*ohlc, spec.tick_size)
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


def _walk_ohlc(
    g: np.random.Generator,
    sigma: float,
    n: int,
    start_price: float,
    tick: float,
    substeps: int = 60,
) -> OHLC:
    """Random-walk OHLC with ``substeps`` Gaussian steps per minute (60: one per second)."""
    steps = g.normal(0.0, sigma / np.sqrt(substeps), size=(n, substeps))
    path = start_price + np.cumsum(steps.ravel()).reshape(n, substeps)
    path = np.round(path / tick) * tick
    c = path[:, -1]
    o = np.concatenate(([start_price], c[:-1]))
    return o, path.max(axis=1), path.min(axis=1), c


def _bootstrap_ohlc(
    g: np.random.Generator, base: Sequence[Bar], n: int, block: int, start_price: float | None
) -> OHLC:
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
    return open_, open_ + rows[:, 1], open_ - rows[:, 2], close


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
    return _to_bars(_walk_ohlc(g, sigma, n, start_price, spec.tick_size), start, spec)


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
    return _to_bars(_bootstrap_ohlc(g, base, n, block, start_price), start, spec)


def prior_weekdays(day: date, n: int) -> list[date]:
    """The ``n`` weekdays before ``day``, oldest first."""
    out: list[date] = []
    d = day
    while len(out) < n:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            out.append(d)
    return out[::-1]


@lru_cache(maxsize=16)
def warmup_times_ns(start: datetime, sessions: int, n: int = RTH_BARS) -> npt.NDArray[np.int64]:
    """Bar open times (ns, UTC) of ``sessions`` sessions of ``n`` bars on the weekdays
    before ``start``'s trading day, each starting at the same time of day as ``start``."""
    day = Session.trading_day(start)
    offset = start - Session.rth_bounds(day)[0]
    opens = np.array(
        [datetime_to_ns(Session.rth_bounds(d)[0] + offset) for d in prior_weekdays(day, sessions)],
        dtype=np.int64,
    )
    out = (opens[:, None] + np.arange(n, dtype=np.int64)[None, :] * NS_PER_MIN).ravel()
    out.flags.writeable = False
    return out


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
        warmup_sessions: Synthetic RTH sessions of history before each
            session; never traded or streamed.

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
        warmup_sessions: int = WARMUP_SESSIONS,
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
        self.warmup_sessions = max(0, warmup_sessions)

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

    def warmup(self, seed: int, r: int, end_price: float) -> BarFrame:
        """Synthetic history before session ``r``: whole sessions on the prior
        weekdays, from the same generator, shifted so the last close is ``end_price``.

        Built as arrays (no ``Bar`` objects): it feeds indicators only.
        """
        ts = warmup_times_ns(self.start, self.warmup_sessions, self.n_bars)
        if len(ts) == 0:
            return BarFrame.empty()
        g = rng("montecarlo-warmup", seed, self.generator, r)
        if self.generator == "block_bootstrap":
            assert self.base is not None
            raw = _bootstrap_ohlc(g, self.base, len(ts), BLOCK_BARS, None)
        else:
            sigma = self.sigma if self.sigma is not None else session_sigma(self.base or [])
            # 12 steps a minute is enough for indicator history and 5x cheaper
            raw = _walk_ohlc(g, sigma, len(ts), end_price, MNQ.tick_size, substeps=12)
        shift = MNQ.round_to_tick(end_price - float(raw[3][-1]))
        ro, rh, rl, rc = raw
        o, h, lo, c = _on_grid(ro + shift, rh + shift, rl + shift, rc + shift, MNQ.tick_size)
        return BarFrame(ts, o, h, lo, c, np.zeros(len(ts)))

    def sample(self, seed: int, r: int) -> tuple[BarFrame, list[Bar]]:
        """(warm-up history, session ``r``)."""
        session = self.session(seed, r)
        history = self.warmup(seed, r, session[0].o) if session else BarFrame.empty()
        return history, session

    def run_all(self, spec: StrategySpec, runs: int = 100, seed: int = 0) -> list[BacktestRun]:
        """Every session's run; only run 0 records its event steps."""
        if runs < 1:
            raise ValueError("runs must be >= 1")
        out: list[BacktestRun] = []
        for r in range(runs):
            history, bars = self.sample(seed, r)
            out.append(
                self.backtester.run(
                    spec,
                    bars,
                    stable_seed("mc-intrabar", seed, r),
                    mode="monte_carlo",
                    record=r == 0,
                    history=history,
                )
            )
        return out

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
