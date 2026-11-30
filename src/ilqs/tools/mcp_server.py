"""MCP stdio server over the tool registry, for ``claude -p --mcp-config``.

Run it as ``python -m ilqs.tools.mcp_server``. The registry comes from a factory
function ``(Settings) -> ToolRegistry``:

- ``--factory pkg.module:function`` or the ``ILQS_TOOL_FACTORY`` environment
  variable points at the real wiring (the lead's composition root);
- otherwise ``default_factory`` is used: it wires what this package can build on
  its own (``search_notes`` over the RAG index, ``draft_order`` and
  ``propose_strategy`` which need nothing) and leaves the other tools answering
  ``E_TOOL_FAILED`` "unavailable".

Each MCP tool has the same name, description and argument fields as the
registry tool, and every call still goes through ``ToolRegistry.call`` (full
validation, errors as data). With ``--journal PATH`` (or ``ILQS_TOOL_JOURNAL``)
every call is appended to a ``ToolJournal`` so the assistant can see calls that
Claude made in its own process.

``write_mcp_config`` writes the JSON file ``claude -p --mcp-config <file>
--strict-mcp-config`` expects. Claude sees the tools as ``mcp__<server>__<tool>``.

Report:
    MCP (M5): the same tools the app uses, served over the Model Context
    Protocol so Claude Code can call them with no glue code.
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import json
import os
import sys
from collections.abc import Callable, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field
from pydantic_core import to_jsonable_python

from ilqs.core.logging import configure
from ilqs.core.settings import Settings, get_settings
from ilqs.tools.catalog import ToolDeps, build_registry
from ilqs.tools.journal import ToolJournal
from ilqs.tools.registry import Tool, ToolRegistry

FACTORY_ENV = "ILQS_TOOL_FACTORY"
JOURNAL_ENV = "ILQS_TOOL_JOURNAL"
SERVER_NAME = "ilqs"

RegistryFactory = Callable[[Settings], ToolRegistry]


def lazy_notes_search(settings: Settings) -> Callable[[str, int], list[Any]]:
    """``search_notes`` backend over ``settings.notes_dir``.

    The RAG index is built (or loaded from ``cache/rag``) once, on the first search,
    so starting the API or the MCP server stays fast.
    """

    @lru_cache(maxsize=1)
    def retriever() -> Any:
        from ilqs.rag.retriever import Retriever

        return Retriever.from_settings(settings)

    def search(query: str, k: int) -> list[Any]:
        return list(retriever().search_notes(query, k))

    return search


def default_deps(settings: Settings) -> ToolDeps:
    """Dependencies this package can provide by itself."""
    return ToolDeps(notes_search=lazy_notes_search(settings), max_qty=settings.max_position)


def default_factory(settings: Settings) -> ToolRegistry:
    """Registry with only self-contained tools wired; the rest answer "unavailable"."""
    return build_registry(default_deps(settings))


def resolve_factory(spec: str | None = None) -> RegistryFactory:
    """Import ``"pkg.module:function"`` (or ``$ILQS_TOOL_FACTORY``); default when unset."""
    spec = spec or os.environ.get(FACTORY_ENV)
    if not spec:
        return default_factory
    module_name, _, attr = spec.partition(":")
    if not attr:
        raise ValueError(f"factory must look like 'pkg.module:function', got {spec!r}")
    fn = getattr(importlib.import_module(module_name), attr)
    if not callable(fn):
        raise TypeError(f"{spec} is not callable")
    return fn  # type: ignore[no-any-return]


def _signature(tool: Tool) -> inspect.Signature:
    """Keyword-only signature mirroring the tool's argument model, for MCP schema generation."""
    params = []
    for name, f in tool.args_model.model_fields.items():
        ann: Any = Annotated[f.annotation, *f.metadata, Field(description=f.description)]  # type: ignore[valid-type]
        default = (
            inspect.Parameter.empty if f.is_required() else f.get_default(call_default_factory=True)
        )
        params.append(
            inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, default=default, annotation=ann)
        )
    return inspect.Signature(params, return_annotation=str)


def mcp_function(
    registry: ToolRegistry, tool: Tool, journal: ToolJournal | None = None
) -> Callable[..., str]:
    """A plain function MCP can register: validates via the registry, returns JSON text."""

    def call(**kwargs: Any) -> str:
        args = to_jsonable_python(kwargs)
        result = registry.call(tool.name, args)
        if journal is not None:
            journal.append(tool.name, args, result)
        return json.dumps({**result.for_model(), "ui_actions": result.ui_actions}, default=str)

    call.__name__ = tool.name
    call.__doc__ = tool.description
    call.__signature__ = _signature(tool)  # type: ignore[attr-defined]
    return call


def _server_class() -> Any:
    """``MCPServer`` (mcp >= 2) or ``FastMCP`` (mcp 1.x)."""
    try:
        from mcp.server.mcpserver import MCPServer

        return MCPServer
    except ImportError:
        from mcp.server.fastmcp import FastMCP

        return FastMCP


def build_server(
    registry: ToolRegistry, name: str = SERVER_NAME, journal: ToolJournal | None = None
) -> Any:
    """An MCP server exposing every registry tool."""
    server = _server_class()(
        name, instructions="iLoveQuantSlop desk tools for MNQ. Tools never send orders."
    )
    for tool_name in registry.names():
        tool = registry.get(tool_name)
        server.add_tool(
            mcp_function(registry, tool, journal), name=tool.name, description=tool.description
        )
    return server


def mcp_tool_names(registry: ToolRegistry, server_name: str = SERVER_NAME) -> list[str]:
    """Names Claude Code uses for these tools (for ``--allowedTools``)."""
    return [f"mcp__{server_name}__{n}" for n in registry.names()]


def write_mcp_config(
    path: Path,
    *,
    server_name: str = SERVER_NAME,
    python: str | None = None,
    factory: str | None = None,
    journal: Path | None = None,
    env: dict[str, str] | None = None,
) -> Path:
    """Write the ``--mcp-config`` JSON for ``claude -p``.

    Args:
        path: Where to write the file.
        server_name: Key under ``mcpServers``; tools appear as ``mcp__<server_name>__<tool>``.
        python: Interpreter to launch; defaults to the current one.
        factory: ``pkg.module:function`` registry factory for the server to use.
        journal: Tool-call journal path for the server to append to.
        env: Extra environment variables for the server process.

    Returns:
        ``path``.
    """
    server_env = dict(env or {})
    if factory:
        server_env[FACTORY_ENV] = factory
    if journal is not None:
        server_env[JOURNAL_ENV] = str(journal)
    entry: dict[str, Any] = {
        "command": python or sys.executable,
        "args": ["-m", "ilqs.tools.mcp_server"],
    }
    if server_env:
        entry["env"] = server_env
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"mcpServers": {server_name: entry}}, indent=2) + "\n")
    return path


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry: serve over stdio, or ``--list`` the tool schemas as JSON lines."""
    p = argparse.ArgumentParser(
        prog="python -m ilqs.tools.mcp_server", description=__doc__.split("\n")[0]
    )
    p.add_argument(
        "--factory",
        help="pkg.module:function returning a ToolRegistry (default: $ILQS_TOOL_FACTORY)",
    )
    p.add_argument("--journal", type=Path, help="append every tool call to this JSONL file")
    p.add_argument("--list", action="store_true", help="print tool schemas as JSON lines and exit")
    p.add_argument("--write-config", type=Path, help="write a claude --mcp-config file and exit")
    a = p.parse_args(argv)
    settings = get_settings()
    configure(settings.log_dir)  # logs go to stderr and the log file; stdout belongs to MCP
    if a.write_config:
        write_mcp_config(a.write_config, factory=a.factory, journal=a.journal)
        print(json.dumps({"event": "mcp_config_written", "path": str(a.write_config)}))
        return 0
    registry = resolve_factory(a.factory)(settings)
    if a.list:
        for s in registry.schemas():
            print(json.dumps(s))
        return 0
    journal_path = a.journal or (
        Path(os.environ[JOURNAL_ENV]) if os.environ.get(JOURNAL_ENV) else None
    )
    journal = ToolJournal(journal_path) if journal_path else None
    build_server(registry, journal=journal).run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
