"""``python -m ilqs.labels``: check the label files and print their status as one JSON line.

Exit code 0 when both files are valid, 1 when any file has a problem. Add
``--export`` to also write ``results/labels_summary.json``.
"""

from __future__ import annotations

import json
import sys

from ilqs.core.settings import get_settings
from ilqs.labels.store import CsvLabelStore


def main(argv: list[str]) -> int:
    store = CsvLabelStore.from_settings(get_settings())
    summary = store.summary()
    if "--export" in argv:
        summary["exported_to"] = str(store.export_summary())
    print(json.dumps({"event": "labels_status", **summary}, sort_keys=True))
    problems = [f"{name}: {p}" for name, ps in summary["problems"].items() for p in ps]
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
