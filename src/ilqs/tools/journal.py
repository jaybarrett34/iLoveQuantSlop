"""Append-only JSONL record of tool calls made outside the assistant's own loop.

When Claude runs through ``claude -p``, it calls our tools via the MCP server in
a separate process, so the assistant never sees those calls directly. The MCP
server appends every call (arguments, result, UI actions) to a journal file and
the assistant reads the new lines after the provider returns. That keeps
``ui_actions`` and the number check working the same for every provider.

Report:
    Tool-call traceability (M5, M6 accountability): every tool call any model
    makes is recorded as data, whichever process ran it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ilqs.tools.registry import ToolResult


class ToolJournal:
    """A JSONL file of ``{"name", "args", "result"}`` rows.

    Args:
        path: File to append to; parent folders are created.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, name: str, args: dict[str, Any], result: ToolResult) -> None:
        """Record one call."""
        row = {"name": name, "args": args, "result": result.model_dump(mode="json")}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, default=str) + "\n")

    def offset(self) -> int:
        """Current end of file, to pass to ``read_since`` later."""
        return self.path.stat().st_size if self.path.exists() else 0

    def read_since(self, offset: int) -> tuple[list[tuple[str, dict[str, Any], ToolResult]], int]:
        """Rows appended after byte ``offset``, and the new offset."""
        if not self.path.exists():
            return [], 0
        with self.path.open("rb") as f:
            f.seek(offset)
            data = f.read()
        rows = []
        for line in data.decode("utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                rows.append(
                    (obj["name"], obj.get("args", {}), ToolResult.model_validate(obj["result"]))
                )
        return rows, offset + len(data)
