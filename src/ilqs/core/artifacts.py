"""Run artifacts: every run writes a folder that charts, the app and the report read from.

Layout::

    artifacts/<run_id>/config.yaml    frozen inputs
    artifacts/<run_id>/events.jsonl   one event per line
    artifacts/<run_id>/metrics.json   headline numbers
    artifacts/<run_id>/*.csv          tables
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from ilqs.core.seeds import stable_seed


def new_run_id(name: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{name}"


class RunArtifacts:
    """Writer for one run folder. Safe to use as a context manager."""

    def __init__(self, root: Path, run_id: str, config: dict[str, Any]) -> None:
        self.run_id = run_id
        self.dir = root / run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        cfg = {
            **config,
            "run_id": run_id,
            "config_hash": stable_seed(json.dumps(config, sort_keys=True, default=str)),
        }
        (self.dir / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=True))
        self._events = (self.dir / "events.jsonl").open("a")

    def event(self, event: str, **payload: Any) -> None:
        row = {
            "ts": datetime.now(UTC).isoformat(),
            "run_id": self.run_id,
            "event": event,
            **payload,
        }
        self._events.write(json.dumps(row, default=str) + "\n")
        self._events.flush()

    def write_json(self, name: str, data: Any) -> Path:
        path = self.dir / name
        path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str))
        return path

    def write_rows(self, name: str, rows: list[dict[str, Any]]) -> Path:
        import csv

        path = self.dir / name
        if not rows:
            path.write_text("")
            return path
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        return path

    def close(self) -> None:
        self._events.close()

    def __enter__(self) -> RunArtifacts:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
