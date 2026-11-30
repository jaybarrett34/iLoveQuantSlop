"""Claude through the Claude Code CLI (``claude -p``), no API key or per-call cost.

Report:
    The Claude half of the model comparison. Each request runs ``claude -p``
    once with ``--output-format json``; structured answers use ``--json-schema``
    so the CLI validates the MarketCall shape before we do. Tools reach Claude
    through our MCP server (``--mcp-config``). Claude 5.5 models do not take a
    temperature, so temperature sweeps run on Gemini only.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import LLMProvider, ProviderFailure, json_schema

RATE_LIMIT_PATTERN = re.compile(
    r"rate.?limit|usage limit|limit reached|too many requests|\b429\b|overloaded", re.IGNORECASE
)


@dataclass(frozen=True)
class RunOutput:
    """What a finished subprocess produced."""

    returncode: int
    stdout: str
    stderr: str


class RunnerTimeoutError(Exception):
    """Raised by a runner when the command exceeds its timeout."""


class Runner(Protocol):
    """Runs a command with ``stdin`` text. Tests inject a fake; nothing else does I/O."""

    def __call__(self, args: Sequence[str], stdin: str, timeout_s: float) -> RunOutput: ...


def subprocess_runner(args: Sequence[str], stdin: str, timeout_s: float) -> RunOutput:
    """Default runner: ``subprocess.run`` with captured text output.

    Raises:
        RunnerTimeoutError: The command ran longer than ``timeout_s``.
        FileNotFoundError: The executable is missing.
    """
    try:
        done = subprocess.run(
            list(args), input=stdin, capture_output=True, text=True, timeout=timeout_s, check=False
        )
    except subprocess.TimeoutExpired as e:
        raise RunnerTimeoutError(str(e)) from e
    return RunOutput(done.returncode, done.stdout, done.stderr)


@dataclass(frozen=True)
class MCPToolConfig:
    """How Claude reaches our tools.

    Attributes:
        config_path: JSON file for ``--mcp-config`` that starts our MCP server.
        server_name: Server key in that file; tool names become ``mcp__<server>__<tool>``.
    """

    config_path: Path
    server_name: str = "ilqs"

    def allowed(self, tools: Sequence[dict[str, Any]]) -> list[str]:
        """``--allowedTools`` entries for the requested tool schemas."""
        return [f"mcp__{self.server_name}__{t['name']}" for t in tools]


class ClaudeCLIProvider(LLMProvider):
    """``LLMProvider`` over the ``claude -p`` command.

    The prompt goes on stdin (the CLI's list flags would otherwise swallow it).
    Built-in tools are turned off and only MCP servers from ``mcp`` load, so a
    call can never touch files or the shell.

    Args:
        model: CLI model alias or full name, e.g. ``sonnet``.
        binary: Path or name of the ``claude`` executable.
        runner: Subprocess runner; inject a fake in tests.
        timeout_s: Seconds before a call is a TIMEOUT.
        mcp: Optional MCP server config that enables tool use.

    Report:
        Converts the CLI's JSON envelope (``result``, ``structured_output``,
        ``usage``, ``is_error``, ``subtype``) into the common result type and
        maps timeouts, crashes and rate limits to counted failure statuses.
    """

    name = "claude"
    supports_temperature = False

    def __init__(
        self,
        model: str,
        binary: str = "claude",
        runner: Runner = subprocess_runner,
        timeout_s: float = 180.0,
        mcp: MCPToolConfig | None = None,
    ) -> None:
        super().__init__(model)
        self.binary = binary
        self.runner = runner
        self.timeout_s = timeout_s
        self.mcp = mcp
        self.supports_tools = mcp is not None

    def build_args(self, req: LLMRequest) -> list[str]:
        """The full argv for one request (prompt excluded; it goes on stdin)."""
        args = [self.binary, "-p", "--output-format", "json", "--model", self.model]
        args += ["--no-session-persistence", "--tools", "", "--strict-mcp-config"]
        if req.system:
            args += ["--append-system-prompt", req.system]
        if req.schema_name:
            args += ["--json-schema", json.dumps(json_schema(req.schema_name))]
        if req.tools:
            if self.mcp is None:
                raise ProviderFailure(
                    LLMStatus.PROVIDER_ERROR, ErrorCode.E_TOOL_FAILED, "tools need an MCP config"
                )
            args += ["--mcp-config", str(self.mcp.config_path)]
            args += ["--allowedTools", ",".join(self.mcp.allowed(req.tools))]
        return args

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        args = self.build_args(req)
        try:
            out = self.runner(args, req.prompt, self.timeout_s)
        except RunnerTimeoutError as e:
            raise ProviderFailure(LLMStatus.TIMEOUT, ErrorCode.E_PROVIDER_TIMEOUT, str(e)) from e
        except OSError as e:
            raise ProviderFailure(
                LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, str(e)
            ) from e
        envelope = _parse_envelope(out.stdout)
        if envelope is None or out.returncode != 0 or envelope.get("is_error"):
            raise _failure(out, envelope)
        return _to_result(envelope)


def _parse_envelope(stdout: str) -> dict[str, Any] | None:
    try:
        obj = json.loads(stdout)
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _failure(out: RunOutput, envelope: dict[str, Any] | None) -> ProviderFailure:
    """Classify a failed run into the right status and error code."""
    env = envelope or {}
    text = " ".join(str(x) for x in (env.get("result", ""), out.stderr, out.stdout))
    if RATE_LIMIT_PATTERN.search(text):
        return ProviderFailure(
            LLMStatus.RATE_LIMITED, ErrorCode.E_PROVIDER_RATE_LIMIT, text.strip()
        )
    if env.get("subtype") == "error_max_structured_output_retries":
        return ProviderFailure(LLMStatus.PARSE_ERROR, ErrorCode.E_PARSE_SCHEMA, text.strip())
    detail = f"exit {out.returncode} subtype={env.get('subtype')}: {text.strip()}"
    return ProviderFailure(LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, detail)


def _to_result(env: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    usage = env.get("usage") or {}
    tokens_in = sum(
        int(usage.get(k, 0) or 0)
        for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    meta: dict[str, Any] = {
        "tokens_in": tokens_in,
        "tokens_out": int(usage.get("output_tokens", 0) or 0),
        "num_turns": env.get("num_turns"),
        "cost_usd": env.get("total_cost_usd"),
    }
    structured = env.get("structured_output")
    if isinstance(structured, dict):
        meta["parsed"] = structured
    text = env.get("result")
    if not isinstance(text, str) or not text:
        text = json.dumps(structured) if structured is not None else ""
    return text, meta
