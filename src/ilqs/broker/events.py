"""Event log for desk actions: in memory for the API, JSONL on disk for the journal."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ilqs.core.artifacts import RunArtifacts
from ilqs.core.models import Event


class EventLog:
    """Keeps every desk event, and mirrors it to a run folder when one is given.

    Args:
        artifacts: Optional run writer; events go to its ``events.jsonl``.
        run_id: Run id used when no writer is given.
    """

    def __init__(self, artifacts: RunArtifacts | None = None, run_id: str = "desk") -> None:
        self.artifacts = artifacts
        self.run_id = artifacts.run_id if artifacts else run_id
        self.events: list[Event] = []

    def emit(self, event: str, **payload: Any) -> Event:
        """Record one event.

        Args:
            event: Event name, for example ``order_submitted``.
            **payload: JSON-serialisable fields.

        Returns:
            The stored event.
        """
        row = Event(ts=datetime.now(UTC), run_id=self.run_id, event=event, payload=payload)
        self.events.append(row)
        if self.artifacts is not None:
            self.artifacts.event(event, **payload)
        return row

    def named(self, event: str) -> list[Event]:
        """Events with a given name, oldest first."""
        return [e for e in self.events if e.event == event]
