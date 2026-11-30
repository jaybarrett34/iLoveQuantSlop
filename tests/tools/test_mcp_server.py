"""The MCP server serves exactly the registry's tools and routes calls through it.

Skipped when the ``mcp`` package is not installed. Nothing here starts a
subprocess or opens stdio; the server object is driven in process.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")

from tools_fakes import SpyBroker

from ilqs.tools.catalog import ToolDeps, build_registry
from ilqs.tools.journal import ToolJournal
from ilqs.tools.mcp_server import (
    FACTORY_ENV,
    JOURNAL_ENV,
    build_server,
    mcp_tool_names,
    write_mcp_config,
)

TICKET = {"side": "sell", "qty": 1, "limit_price": 20000, "stop_loss": 20010, "take_profit": 19980}


def _listed(server: Any) -> dict[str, Any]:
    return {t.name: t for t in asyncio.run(server.list_tools())}


def _schema(tool: Any) -> dict[str, Any]:
    schema = getattr(tool, "input_schema", None) or tool.inputSchema
    return dict(schema)


def _text(result: Any) -> dict[str, Any]:
    content = result.content if hasattr(result, "content") else result[0]
    item = content[0] if isinstance(content, list | tuple) else content
    return dict(json.loads(item.text))


def test_mcp_server_lists_the_same_tools_as_the_registry() -> None:
    registry = build_registry()
    listed = _listed(build_server(registry))
    assert sorted(listed) == sorted(registry.names())
    for name, tool in listed.items():
        assert tool.description == registry.get(name).description


def test_mcp_schemas_match_registry_fields_and_required() -> None:
    registry = build_registry()
    for name, tool in _listed(build_server(registry)).items():
        mcp_schema, ours = _schema(tool), registry.get(name).parameters()
        assert set(mcp_schema.get("properties", {})) == set(ours.get("properties", {})), name
        assert set(mcp_schema.get("required", [])) == set(ours.get("required", [])), name


def test_mcp_call_goes_through_the_registry_and_is_journaled(tmp_path: Path) -> None:
    broker = SpyBroker()
    journal = ToolJournal(tmp_path / "tools.jsonl")
    server = build_server(build_registry(ToolDeps(broker=broker)), journal=journal)
    reply = _text(asyncio.run(server.call_tool("draft_order", TICKET)))
    assert reply["ok"] is True
    assert reply["output"]["sent"] is False
    assert broker.submitted == []
    rows, _ = journal.read_since(0)
    assert [(name, result.ok) for name, _, result in rows] == [("draft_order", True)]


def test_mcp_registry_errors_come_back_as_data() -> None:
    server = build_server(build_registry())
    reply = _text(asyncio.run(server.call_tool("draft_order", {**TICKET, "stop_loss": 19990})))
    assert reply["ok"] is False
    assert reply["error_code"] == "E_TOOL_FAILED"


def test_mcp_config_points_claude_at_this_server(tmp_path: Path) -> None:
    path = write_mcp_config(
        tmp_path / "mcp.json",
        python="/usr/bin/python3",
        factory="pkg.mod:fn",
        journal=tmp_path / "j",
    )
    entry = json.loads(path.read_text())["mcpServers"]["ilqs"]
    assert entry["command"] == "/usr/bin/python3"
    assert entry["args"] == ["-m", "ilqs.tools.mcp_server"]
    assert entry["env"] == {FACTORY_ENV: "pkg.mod:fn", JOURNAL_ENV: str(tmp_path / "j")}
    assert mcp_tool_names(build_registry())[0] == "mcp__ilqs__get_bars"
