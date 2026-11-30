"""Structured logging: JSON lines to a file, readable text to stderr.

stdout is reserved for machine-readable command output (see ``emit``).
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog

from ilqs.core.errors import ErrorCode

_configured = False


def configure(log_dir: Path | None = None, level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_dir / "app.jsonl"))
    logging.basicConfig(level=level, handlers=handlers, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
    )
    _configured = True


def get_logger(component: str) -> Any:
    return structlog.get_logger(component=component)


def log_error(log: Any, code: ErrorCode, message: str, **context: Any) -> None:
    """The one way to log a caught error: always with a code and context."""
    log.error(message, error_code=str(code), **context)


def emit(event: str, run_id: str = "-", stream: Any = None, **payload: Any) -> None:
    """Write one machine-readable event to stdout as a JSON line."""
    out = stream or sys.stdout
    row = {"ts": datetime.now(UTC).isoformat(), "run_id": run_id, "event": event, **payload}
    out.write(json.dumps(row, default=str) + "\n")
    out.flush()
