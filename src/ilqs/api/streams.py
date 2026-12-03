"""Streaming helpers: the shared live-bar hub, backtest jobs, pacing and run artifacts.

Report:
    The animated backtest. The runner computes every event first (fills and
    P&L are code), then the server paces the ``bar`` events so a full session
    replays in about ten seconds; ``speed`` divides that time. Each run also
    writes ``artifacts/<run_id>/`` with its config, events and summary.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from ilqs.api.protocols import StrategyStore
from ilqs.api.schemas import BacktestErrorPayload, BacktestRequest, BarMessage, TickMessage
from ilqs.broker.market_stream import MarketFeed, forming_of
from ilqs.core.artifacts import RunArtifacts, new_run_id
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.interfaces import BacktestRunner
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import BacktestEvent, Bar, StrategySpec

log = get_logger("api.streams")

Message = dict[str, Any]


class MarketHub:
    """One feed task fanned out to every ``/ws/market`` subscriber.

    Args:
        feed: Live bar feed.
        on_bar: Called for every bar before it is broadcast; returns extra
            messages (fills, state) to send after the bar.
    """

    def __init__(
        self,
        feed: MarketFeed,
        on_bar: Callable[[Bar], list[Message]],
        on_tick: Callable[[Bar], None] | None = None,
        tick_interval: float = 0.25,
    ) -> None:
        self.feed = feed
        self.on_bar = on_bar
        self.on_tick = on_tick
        self.tick_interval = tick_interval
        self.subscribers: set[asyncio.Queue[Message | None]] = set()
        self._task: asyncio.Task[None] | None = None

    def subscribe(self) -> asyncio.Queue[Message | None]:
        """Register a subscriber and start the feed if it is not running."""
        q: asyncio.Queue[Message | None] = asyncio.Queue(maxsize=2000)
        self.subscribers.add(q)
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())
        return q

    def unsubscribe(self, q: asyncio.Queue[Message | None]) -> None:
        """Remove a subscriber."""
        self.subscribers.discard(q)

    def broadcast(self, item: Message | None) -> None:
        """Queue one message for every subscriber (dropped for a full queue)."""
        for q in list(self.subscribers):
            with contextlib.suppress(asyncio.QueueFull):
                q.put_nowait(item)

    async def _ticker(self) -> None:
        """Broadcast the forming bar whenever it changes, so the chart moves intra-minute."""
        last: Bar | None = None
        while True:
            bar = forming_of(self.feed)
            if bar is not None and bar != last:
                last = bar
                if self.on_tick is not None:
                    self.on_tick(bar)
                self.broadcast(TickMessage(bar=bar).model_dump(mode="json"))
            await asyncio.sleep(self.tick_interval)

    async def _run(self) -> None:
        ticker = asyncio.get_running_loop().create_task(self._ticker())
        try:
            async for bar in self.feed.stream():
                extra = await asyncio.to_thread(self.on_bar, bar)
                self.broadcast(BarMessage(bar=bar).model_dump(mode="json"))
                for msg in extra:
                    self.broadcast(msg)
        except IlqsError as e:
            log_error(log, e.code, "market feed stopped", detail=e.message)
        finally:
            ticker.cancel()
            self.broadcast(None)

    async def stop(self) -> None:
        """Cancel the feed task."""
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task


def record_run(
    root: Path, run_id: str, config: dict[str, Any], events: list[BacktestEvent]
) -> Path:
    """Write ``config.yaml``, ``events.jsonl`` and ``metrics.json`` for a run.

    Args:
        root: Artifacts folder.
        run_id: Run id.
        config: Frozen inputs.
        events: All events.

    Returns:
        The run folder.
    """
    with RunArtifacts(root, run_id, config) as art:
        for ev in events:
            art.event(ev.kind, seq=ev.seq, payload=ev.payload)
        summary = next((e.payload for e in reversed(events) if e.kind == "summary"), None)
        art.write_json("metrics.json", summary or {"error": events[-1].payload if events else {}})
        return art.dir


class BacktestJobs:
    """Backtest runs by id: pending requests (``POST /backtest``) and finished runs (tools).

    Args:
        runner: The backtest runner.
        strategies: Store to load specs from.
        artifacts_dir: Where each run's folder is written.
    """

    def __init__(
        self, runner: BacktestRunner, strategies: StrategyStore, artifacts_dir: Path
    ) -> None:
        self.runner = runner
        self.strategies = strategies
        self.artifacts_dir = artifacts_dir
        self.pending: dict[str, BacktestRequest] = {}
        self.done: dict[str, list[BacktestEvent]] = {}
        self._lock = threading.Lock()

    def create(self, req: BacktestRequest) -> str:
        """Store a request and return its new run id."""
        rid = f"{new_run_id(req.strategy)}-{uuid.uuid4().hex[:6]}"
        with self._lock:
            self.pending[rid] = req
        return rid

    def record(self, run_id: str, config: dict[str, Any], events: list[BacktestEvent]) -> None:
        """Keep a finished run's events and write its artifacts."""
        with self._lock:
            self.done[run_id] = events
        record_run(self.artifacts_dir, run_id, config, events)

    def known(self, run_id: str) -> bool:
        """True for a pending or finished run."""
        return run_id in self.pending or run_id in self.done

    def events(self, run_id: str) -> list[BacktestEvent]:
        """Every event of a run, computing it first if it is still pending.

        Raises:
            IlqsError: ``E_DATA_MISSING`` for an unknown run id.
        """
        if run_id in self.done:
            return self.done[run_id]
        with self._lock:
            req = self.pending.pop(run_id, None)
        if req is None:
            raise IlqsError(ErrorCode.E_DATA_MISSING, "unknown backtest run", run_id=run_id)
        events = self._compute(req, run_id)
        self.record(run_id, req.model_dump(mode="json"), events)
        return events

    def _compute(self, req: BacktestRequest, run_id: str) -> list[BacktestEvent]:
        try:
            spec = self.strategies.get(req.strategy)
            opts: dict[str, object] = {"run_id": run_id}
            if req.mode == "monte_carlo":
                opts["runs"] = req.runs
            if req.date:
                opts["date"] = req.date
            return list(self.runner.stream(spec, req.mode, req.seed, **opts))
        except FileNotFoundError:
            return self._error(
                run_id,
                IlqsError(ErrorCode.E_DATA_MISSING, "unknown strategy", strategy=req.strategy),
            )
        except IlqsError as e:
            return self._error(run_id, e)

    @staticmethod
    def _error(run_id: str, e: IlqsError) -> list[BacktestEvent]:
        log_error(log, e.code, "backtest failed", run_id=run_id, detail=e.message)
        payload = BacktestErrorPayload(error_code=str(e.code), message=e.message)
        return [
            BacktestEvent(
                run_id=run_id, seq=0, kind="error", payload=payload.model_dump(mode="json")
            )
        ]


class RecordingRunner:
    """Wraps a runner so every run streamed through it (by a tool) becomes a replayable job.

    Args:
        inner: The real runner.
        jobs: Where finished runs are kept.
    """

    def __init__(self, inner: BacktestRunner, jobs: BacktestJobs) -> None:
        self.inner = inner
        self.jobs = jobs

    def stream(
        self, spec: StrategySpec, mode: str, seed: int, **opts: object
    ) -> Iterator[BacktestEvent]:
        """Yield the inner runner's events and record them under their run id."""
        opts.setdefault("run_id", f"{new_run_id(spec.name)}-{uuid.uuid4().hex[:6]}")
        events: list[BacktestEvent] = []
        for ev in self.inner.stream(spec, mode, seed, **opts):
            events.append(ev)
            yield ev
        if events:
            config = {
                "strategy": spec.name,
                "mode": mode,
                "seed": seed,
                **{k: str(v) for k, v in opts.items()},
            }
            self.jobs.record(events[0].run_id, config, events)


def bar_delay(events: list[BacktestEvent], pace_seconds: float, speed: float) -> float:
    """Seconds to wait after each ``bar`` event so the run lasts ``pace_seconds / speed``."""
    n = sum(e.kind == "bar" for e in events)
    return (pace_seconds / speed) / n if n else 0.0
