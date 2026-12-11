"""The ``ilqs`` command line.

Every command writes JSON lines to stdout (``ts``, ``run_id``, ``event`` and a
payload) and human-readable progress to stderr. Commands that run something
also write ``artifacts/<run_id>/``.

    ilqs serve                                   API on 127.0.0.1:8765
    ilqs bars --date 2025-03-14                  one RTH session of 1m bars
    ilqs backtest --strategy trend_pullback --date 2025-03-14
    ilqs montecarlo --strategy trend_pullback --runs 100 --seed 7
    ilqs eval run configs/smoke.yaml --provider fake
    ilqs labels export

"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from typing import Annotated, Any

import typer

from ilqs.core.artifacts import new_run_id
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import configure, emit
from ilqs.core.models import BacktestEvent
from ilqs.core.settings import get_settings
from ilqs.core.timeutil import CT
from ilqs.eval.cli import eval_app

app = typer.Typer(help="iLoveQuantSlop: MNQ desk, backtests and evaluation.", no_args_is_help=True)
labels_app = typer.Typer(help="Human label files.", no_args_is_help=True)
app.add_typer(eval_app, name="eval")
app.add_typer(labels_app, name="labels")


@app.callback()
def _setup() -> None:
    """Route logs to stderr and ``logs/app.jsonl`` so stdout carries only JSON lines."""
    configure(get_settings().log_dir)


def progress(message: str) -> None:
    """One human-readable line on stderr."""
    print(message, file=sys.stderr, flush=True)


def fail(run_id: str, e: IlqsError) -> None:
    """Emit an ``error`` event and exit 1."""
    emit("error", run_id, error_code=str(e.code), message=e.message)
    progress(f"error {e.code}: {e.message}")
    raise typer.Exit(1)


def run_backtest(strategy: str, mode: str, seed: int, **opts: Any) -> None:
    """Stream one backtest as JSON lines and write its artifacts."""
    from ilqs.api.services import history_source
    from ilqs.api.streams import record_run
    from ilqs.sim import Backtester
    from ilqs.strategy.io import StrategyStore

    s = get_settings()
    run_id = new_run_id(strategy)
    try:
        try:
            spec = StrategyStore(s).get(strategy)
        except FileNotFoundError as e:
            raise IlqsError(ErrorCode.E_DATA_MISSING, f"no strategy named {strategy}") from e
        bars = history_source(s, fake=False)
        progress(f"{mode} {strategy} seed={seed} on {type(bars).__name__}")
        events: list[BacktestEvent] = []
        for ev in Backtester(source=bars, pace_seconds=0.0).stream(
            spec, mode, seed, run_id=run_id, **opts
        ):
            events.append(ev)
            emit(ev.kind, run_id, seq=ev.seq, payload=ev.payload)
    except IlqsError as e:
        fail(run_id, e)
    folder = record_run(
        s.artifacts_dir,
        run_id,
        {"strategy": strategy, "mode": mode, "seed": seed, **{k: str(v) for k, v in opts.items()}},
        events,
    )
    emit("artifacts", run_id, path=str(folder))
    progress(f"wrote {folder}")


@app.command()
def serve(
    host: Annotated[str | None, typer.Option(help="Bind address")] = None,
    port: Annotated[int | None, typer.Option(help="Port")] = None,
) -> None:
    """Run the API (127.0.0.1:8765 by default). ``ILQS_PROVIDER=fake`` needs no keys."""
    from ilqs.api.app import main

    s = get_settings()
    emit("serve", "-", host=host or s.api_host, port=port or s.api_port)
    progress(f"serving on http://{host or s.api_host}:{port or s.api_port}")
    main(host, port)


@app.command()
def bars(day: Annotated[str, typer.Option("--date", help="Session date, YYYY-MM-DD")]) -> None:
    """Print one regular-hours session of 1-minute bars, one JSON line per bar."""
    from ilqs.api.services import history_source

    run_id = new_run_id("bars")
    d = date.fromisoformat(day)
    start = datetime.combine(d, datetime.min.time().replace(hour=8, minute=30), tzinfo=CT)
    source = history_source(get_settings(), fake=False)
    try:
        rows = source.bars(start, start + timedelta(minutes=390))
    except IlqsError as e:
        fail(run_id, e)
    progress(f"{len(rows)} bars from {type(source).__name__}")
    for b in rows:
        emit("bar", run_id, **b.model_dump(mode="json"))
    emit("done", run_id, bars=len(rows), source=type(source).__name__)


@app.command()
def backtest(
    strategy: Annotated[str, typer.Option(help="Strategy name")],
    day: Annotated[str, typer.Option("--date", help="Session date, YYYY-MM-DD")],
    seed: Annotated[int, typer.Option(help="Intrabar path seed")] = 0,
) -> None:
    """Replay a saved strategy on one prior session."""
    run_backtest(strategy, "prior_data", seed, date=date.fromisoformat(day))


@app.command()
def montecarlo(
    strategy: Annotated[str, typer.Option(help="Strategy name")],
    runs: Annotated[int, typer.Option(help="Simulated sessions")] = 100,
    seed: Annotated[int, typer.Option(help="Seed")] = 7,
) -> None:
    """Run a saved strategy on Monte Carlo sessions."""
    run_backtest(strategy, "monte_carlo", seed, runs=runs)


@labels_app.command("export")
def labels_export() -> None:
    """Write results/labels_summary.json from the label CSVs."""
    from ilqs.labels.store import LabelsStore

    out = LabelsStore(get_settings()).export()
    emit("labels_exported", "-", path=str(out["path"]))
    progress(f"wrote {out['path']}")


if __name__ == "__main__":
    app()
