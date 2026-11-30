"""Result JSON store and the file-name guard used by the API."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ilqs.core.errors import ErrorCode, IlqsError

NAME_RE = re.compile(r"^[a-z0-9_]{1,64}$")


def safe_name(name: str, what: str) -> str:
    """Reject names that could escape their folder.

    Args:
        name: File stem from a URL.
        what: Label for the error message.

    Returns:
        The same name.

    Raises:
        IlqsError: ``E_DATA_MISSING`` for anything but ``[a-z0-9_]``.
    """
    if not NAME_RE.match(name):
        raise IlqsError(ErrorCode.E_DATA_MISSING, f"bad {what} name", name=name)
    return name


class JsonResultsStore:
    """Reads ``results/<name>.json``.

    Args:
        root: The results folder.
    """

    def __init__(self, root: Path) -> None:
        self.root = root

    def names(self) -> list[str]:
        """Result names available."""
        return sorted(p.stem for p in self.root.glob("*.json"))

    def get(self, name: str) -> dict[str, Any]:
        """One result file. Raises ``E_DATA_MISSING`` when absent or not an object."""
        path = self.root / f"{safe_name(name, 'result')}.json"
        if not path.exists():
            raise IlqsError(ErrorCode.E_DATA_MISSING, "no such result", name=name)
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            raise IlqsError(ErrorCode.E_DATA_INVALID, "result is not an object", name=name)
        return data
