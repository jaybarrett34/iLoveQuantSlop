"""Dump the wire contract (``ilqs.api.schemas``) for the app's drift check.

``contract()`` turns the JSON schema of every model in ``WIRE_MODELS``, and of
every model nested in them, into ``{name: {"fields": [...], "required": [...]}}``.
``app/src/api/contract.json`` is this output; ``app/scripts/check-contract.mjs``
compares it with the interfaces in ``app/src/api/types.ts``.

    python -m ilqs.api.contract            write app/src/api/contract.json
    python -m ilqs.api.contract --check    exit 1 if the file is stale
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ilqs.api.schemas import REQUEST_MODELS, RESPONSE_MODELS
from ilqs.core.settings import REPO_ROOT

CONTRACT_PATH = REPO_ROOT / "app" / "src" / "api" / "contract.json"


def _object(schema: dict[str, Any]) -> dict[str, list[str]] | None:
    props = schema.get("properties")
    if schema.get("type") != "object" or not isinstance(props, dict):
        return None
    return {"fields": list(props), "required": list(schema.get("required", []))}


def _collect(model: type[BaseModel], mode: str, out: dict[str, dict[str, list[str]]]) -> None:
    schema = model.model_json_schema(mode=mode)  # type: ignore[arg-type]
    found = {model.__name__: schema, **schema.get("$defs", {})}
    for name, sub in found.items():
        entry = _object(sub)
        if entry is not None:
            out.setdefault(name, entry)


def contract() -> dict[str, Any]:
    """Field names and required fields of every wire model, sorted by model name."""
    models: dict[str, dict[str, list[str]]] = {}
    for m in RESPONSE_MODELS:
        _collect(m, "serialization", models)
    for m in REQUEST_MODELS:
        _collect(m, "validation", models)
    return {
        "source": "src/ilqs/api/schemas.py",
        "regenerate": "python -m ilqs.api.contract",
        "models": dict(sorted(models.items())),
    }


def render() -> str:
    """The contract as the exact text of ``contract.json`` (2-space JSON, LF, trailing newline)."""
    return json.dumps(contract(), indent=2) + "\n"


def main(argv: list[str]) -> int:
    """Write the contract file, or with ``--check`` report whether it is current."""
    path = Path(CONTRACT_PATH)
    if "--check" in argv:
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        stale = current != render()
        print(json.dumps({"event": "contract_check", "path": str(path), "stale": stale}))
        return 1 if stale else 0
    path.write_text(render(), encoding="utf-8", newline="\n")
    print(json.dumps({"event": "contract_written", "path": str(path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
