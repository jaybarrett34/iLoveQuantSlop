"""ClaudeCLIProvider: argv building, envelope parsing and failure mapping (fake runner only)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from llm_helpers import VALID_CALL, FakeRunner, envelope, ok_run

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.providers.claude_cli import (
    ClaudeCLIProvider,
    MCPToolConfig,
    RunnerTimeoutError,
    RunOutput,
    subprocess_runner,
)

CALL_REQ = LLMRequest(system="be terse", prompt="call MNQ", schema_name="MarketCall")
TOOL = {"name": "get_bars", "description": "bars", "parameters": {"type": "object"}}


def _provider(
    *outputs: RunOutput | Exception, mcp: MCPToolConfig | None = None
) -> tuple[ClaudeCLIProvider, FakeRunner]:
    runner = FakeRunner(*outputs)
    return ClaudeCLIProvider("sonnet", runner=runner, mcp=mcp), runner


def _flag(args: list[str], name: str) -> str:
    return args[args.index(name) + 1]


def test_schema_request_passes_json_schema_and_prompt_on_stdin() -> None:
    provider, runner = _provider(ok_run(envelope(structured=VALID_CALL)))
    provider.complete(CALL_REQ)
    args, stdin = runner.calls[0]
    schema = json.loads(_flag(args, "--json-schema"))
    assert set(schema["required"]) >= {"direction", "confidence", "horizon_minutes", "rationale"}
    assert _flag(args, "--output-format") == "json"
    assert _flag(args, "--model") == "sonnet"
    assert _flag(args, "--append-system-prompt") == "be terse"
    assert stdin == "call MNQ"
    assert "call MNQ" not in args


def test_plain_request_has_no_schema_or_system_flags() -> None:
    provider, runner = _provider(ok_run(envelope(result="hello")))
    result = provider.complete(LLMRequest(prompt="hi"))
    args, _ = runner.calls[0]
    assert "--json-schema" not in args
    assert "--append-system-prompt" not in args
    assert result.text == "hello"


def test_builtin_tools_disabled_and_only_explicit_mcp_servers_load() -> None:
    provider, runner = _provider(ok_run(envelope(result="x")))
    provider.complete(LLMRequest(prompt="hi"))
    args, _ = runner.calls[0]
    assert _flag(args, "--tools") == ""
    assert "--strict-mcp-config" in args
    assert "--mcp-config" not in args


def test_tools_use_mcp_config_and_allowed_tool_names(tmp_path: Path) -> None:
    mcp = MCPToolConfig(config_path=tmp_path / "mcp.json", server_name="ilqs")
    provider, runner = _provider(ok_run(envelope(result="done")), mcp=mcp)
    provider.complete(LLMRequest(prompt="use tools", tools=[TOOL]))
    args, _ = runner.calls[0]
    assert _flag(args, "--mcp-config") == str(tmp_path / "mcp.json")
    assert _flag(args, "--allowedTools") == "mcp__ilqs__get_bars"
    assert provider.supports_tools


def test_tools_without_mcp_config_fail_without_running() -> None:
    provider, runner = _provider()
    result = provider.complete(LLMRequest(prompt="use tools", tools=[TOOL]))
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert result.error_code == ErrorCode.E_TOOL_FAILED
    assert runner.calls == []


def test_structured_output_is_used_when_result_text_is_empty() -> None:
    provider, _ = _provider(ok_run(envelope(result="", structured=VALID_CALL)))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.OK
    assert result.parsed is not None
    assert result.parsed["direction"] == "down"
    assert json.loads(result.text) == VALID_CALL


def test_structured_output_wins_over_prose_result() -> None:
    provider, _ = _provider(ok_run(envelope(result="Here you go.", structured=VALID_CALL)))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.OK
    assert result.parsed is not None
    assert result.parsed["confidence"] == pytest.approx(0.62)


def test_tokens_include_cache_reads_and_writes() -> None:
    usage = {
        "input_tokens": 10,
        "cache_creation_input_tokens": 5,
        "cache_read_input_tokens": 100,
        "output_tokens": 7,
    }
    provider, _ = _provider(ok_run(envelope(result="x", usage=usage)))
    result = provider.complete(LLMRequest(prompt="hi"))
    assert (result.tokens_in, result.tokens_out) == (115, 7)


def test_timeout_maps_to_timeout_status() -> None:
    provider, _ = _provider(RunnerTimeoutError("180 s"))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.TIMEOUT
    assert result.error_code == ErrorCode.E_PROVIDER_TIMEOUT


def test_missing_binary_maps_to_provider_error() -> None:
    provider, _ = _provider(FileNotFoundError("claude"))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert result.error_code == ErrorCode.E_PROVIDER_ERROR


def test_rate_limit_text_on_stderr_maps_to_rate_limited() -> None:
    out = RunOutput(returncode=1, stdout="", stderr="API Error: 429 Too Many Requests")
    provider, _ = _provider(out)
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.RATE_LIMITED
    assert result.error_code == ErrorCode.E_PROVIDER_RATE_LIMIT


def test_usage_limit_in_error_envelope_maps_to_rate_limited() -> None:
    body = envelope(result="Claude AI usage limit reached|1764547200", is_error=True)
    provider, _ = _provider(RunOutput(returncode=1, stdout=body, stderr=""))
    assert provider.complete(CALL_REQ).status is LLMStatus.RATE_LIMITED


def test_error_envelope_with_zero_exit_is_still_a_failure() -> None:
    body = envelope(result="something broke", is_error=True, subtype="error_during_execution")
    provider, _ = _provider(ok_run(body))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert result.error_detail is not None
    assert "error_during_execution" in result.error_detail


def test_nonzero_exit_reports_exit_code() -> None:
    provider, _ = _provider(RunOutput(returncode=2, stdout="", stderr="bad flag"))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert result.error_detail is not None
    assert "exit 2" in result.error_detail


def test_non_json_stdout_is_provider_error_not_parse_error() -> None:
    provider, _ = _provider(ok_run("Welcome to Claude Code!"))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.PROVIDER_ERROR


def test_structured_output_retries_exhausted_is_parse_error() -> None:
    body = envelope(is_error=True, subtype="error_max_structured_output_retries")
    provider, _ = _provider(RunOutput(returncode=1, stdout=body, stderr=""))
    result = provider.complete(CALL_REQ)
    assert result.status is LLMStatus.PARSE_ERROR
    assert result.error_code == ErrorCode.E_PARSE_SCHEMA


def test_does_not_claim_temperature_support() -> None:
    assert ClaudeCLIProvider("sonnet").supports_temperature is False


def test_subprocess_runner_feeds_stdin_and_captures_output() -> None:
    code = "import sys; d = sys.stdin.read(); print(d.upper()); sys.exit(3)"
    out = subprocess_runner([sys.executable, "-c", code], "mnq", timeout_s=30)
    assert (out.returncode, out.stdout.strip()) == (3, "MNQ")


def test_subprocess_runner_raises_on_timeout() -> None:
    with pytest.raises(RunnerTimeoutError):
        subprocess_runner([sys.executable, "-c", "while True: pass"], "", timeout_s=0.3)
