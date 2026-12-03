"""The assistant loop: tool calls, the cap, routing, UI actions and number flags."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ilqs.agents.assistant import Assistant
from ilqs.agents.models import ChatMessage
from ilqs.agents.prompts import FINAL_NUDGE
from ilqs.api.schemas import ChatReply
from ilqs.core.errors import ErrorCode
from ilqs.core.models import Bar, LLMRequest, LLMStatus
from ilqs.llm.base import FakeProvider, ProviderFailure
from ilqs.tools.journal import ToolJournal
from ilqs.tools.registry import ToolRegistry

REPLAY = '{"tool": "replay_strategy", "args": {"strategy": "trend_pullback", "date": "2025-03-14"}}'


def _final(text: str) -> str:
    return json.dumps({"final": text})


def test_tool_result_is_narrated_without_flags(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    llm = scripted([REPLAY, _final("Replay done: 3 trades, net $42.5, win rate 66.67%.")])
    turn = Assistant(llm, registry).run("Replay trend_pullback on 2025-03-14")
    assert [t.name for t in turn.tool_calls] == ["replay_strategy"]
    assert turn.tool_calls[0].ok
    assert turn.flags == []
    assert turn.final_text.startswith("Replay done")
    assert [m.role for m in turn.messages] == ["user", "tool", "assistant"]


def test_invented_number_is_flagged(scripted: Callable[..., Any], registry: ToolRegistry) -> None:
    llm = scripted([REPLAY, _final("Replay done: net $999.5 over 3 trades.")])
    turn = Assistant(llm, registry).run("Replay trend_pullback on 2025-03-14")
    assert [f.token for f in turn.flags] == ["$999.5"]
    assert turn.flags[0].error_code == str(ErrorCode.E_HALLUCINATED_NUMBER)


def test_tool_result_is_shown_to_the_model_on_the_next_round(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    llm = scripted([REPLAY, _final("done")])
    Assistant(llm, registry).run("Replay trend_pullback on 2025-03-14")
    assert "42.5" not in llm.calls[0].prompt
    assert "42.5" in llm.calls[1].prompt


def test_backtest_action_carries_mode_run_id_and_strategy(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    llm = scripted([REPLAY, _final("done")])
    turn = Assistant(llm, registry).run("Replay trend_pullback on 2025-03-14")
    (action,) = turn.ui_actions
    assert action["type"] == "backtest"
    assert action["mode"] == "prior_data"
    assert action["run_id"] == "prior_data-trend_pullback-0"
    assert action["strategy"] == "trend_pullback"
    assert action["date"] == "2025-03-14"


def test_firm_route_rewrites_the_wrong_backtest_tool(
    scripted: Callable[..., Any], registry: ToolRegistry, runner: Any
) -> None:
    llm = scripted([REPLAY, _final("done")])
    turn = Assistant(llm, registry).run("Run trend_pullback through Monte Carlo")
    call = turn.tool_calls[0]
    assert (call.name, call.rerouted_from) == ("run_monte_carlo", "replay_strategy")
    assert runner.calls[0][1] == "monte_carlo"
    assert turn.ui_actions[0]["mode"] == "monte_carlo"
    assert turn.route is not None
    assert turn.route.mode == "monte_carlo"


def test_ambiguous_route_keeps_the_models_choice(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    mc = '{"tool": "run_monte_carlo", "args": {"strategy": "trend_pullback"}}'
    turn = Assistant(scripted([mc, _final("done")]), registry).run("Backtest trend_pullback")
    assert turn.tool_calls[0].name == "run_monte_carlo"
    assert turn.tool_calls[0].rerouted_from is None


def test_tool_calls_stop_at_the_cap(scripted: Callable[..., Any], registry: ToolRegistry) -> None:
    listing = '{"tool": "list_strategies", "args": {}}'
    llm = scripted([listing] * 6 + [_final("Here is what I found.")])
    turn = Assistant(llm, registry, max_tool_calls=6).run("what strategies do I have?")
    assert len(turn.tool_calls) == 6
    last = llm.calls[-1]
    assert FINAL_NUDGE in last.prompt
    assert '"list_strategies"' not in last.system  # no tools offered after the cap
    assert turn.status == "ok"


def test_model_that_keeps_calling_tools_ends_with_tool_limit(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    listing = '{"tool": "list_strategies", "args": {}}'
    turn = Assistant(scripted([listing] * 8), registry, max_tool_calls=2).run("list them")
    assert (len(turn.tool_calls), turn.status) == (2, "tool_limit")
    assert turn.messages[-1].role == "assistant"


def test_draft_order_and_propose_strategy_produce_ui_actions(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    draft = {
        "tool": "draft_order",
        "args": {
            "side": "buy",
            "qty": 1,
            "limit_price": 20000,
            "stop_loss": 19990,
            "take_profit": 20020,
        },
    }
    spec = {
        "name": "my_orb",
        "description": "opening range break",
        "entry": {"when": "close > or_high"},
    }
    propose = {"tool": "propose_strategy", "args": {"spec": spec}}
    llm = scripted([json.dumps(draft), json.dumps(propose), _final("Ticket and spec ready.")])
    turn = Assistant(llm, registry).run("Draft a long and write me an ORB strategy")
    types = [a["type"] for a in turn.ui_actions]
    assert types == ["ticket", "confirm_strategy"]
    assert turn.ui_actions[0]["ticket"]["price"] == 20000
    assert turn.ui_actions[1]["spec"]["name"] == "my_orb"


def test_failed_tool_is_recorded_not_raised(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    bad = '{"tool": "get_strategy", "args": {"name": "nope"}}'
    turn = Assistant(scripted([bad, _final("That strategy does not exist.")]), registry).run("x")
    assert not turn.tool_calls[0].ok
    assert turn.tool_calls[0].error_code == str(ErrorCode.E_TOOL_FAILED)
    assert '"ok": false' in turn.messages[1].content


def test_provider_failure_returns_provider_error(registry: ToolRegistry) -> None:
    class Down(FakeProvider):
        def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
            raise ProviderFailure(LLMStatus.TIMEOUT, ErrorCode.E_PROVIDER_TIMEOUT, "slow")

    turn = Assistant(Down(), registry).run("hello")
    assert turn.status == "provider_error"
    assert turn.error_code == str(ErrorCode.E_PROVIDER_TIMEOUT)
    assert turn.tool_calls == []


def test_native_tool_calls_are_run_and_tools_are_offered(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    call = {"id": "c1", "name": "list_strategies", "arguments": {}}
    llm = scripted(
        [("", {"tool_calls": [call]}), ("You have trend_pullback.", {})], supports_tools=True
    )
    turn = Assistant(llm, registry).run("what strategies?")
    assert [(t.id, t.name, t.ok) for t in turn.tool_calls] == [("c1", "list_strategies", True)]
    assert {t["name"] for t in llm.calls[0].tools} >= {"list_strategies", "draft_order"}
    assert turn.final_text == "You have trend_pullback."


def test_mcp_journal_calls_become_records_and_actions(
    scripted: Callable[..., Any], registry: ToolRegistry, tmp_path: Path
) -> None:
    journal = ToolJournal(tmp_path / "journal.jsonl")
    args = {"strategy": "trend_pullback", "runs": 50}

    def claude_runs_tool(req: LLMRequest) -> None:
        journal.append("run_monte_carlo", args, registry.call("run_monte_carlo", args))

    llm = scripted(
        ["Monte Carlo finished with 3 trades."], supports_tools=True, on_call=claude_runs_tool
    )
    turn = Assistant(llm, registry, journal=journal).run("monte carlo trend_pullback")
    assert [(t.name, t.external) for t in turn.tool_calls] == [("run_monte_carlo", True)]
    assert turn.ui_actions[0]["mode"] == "monte_carlo"
    assert turn.ui_actions[0]["runs"] == 50
    assert turn.flags == []


def test_numbers_derived_from_fetched_bars_are_not_flagged(
    scripted: Callable[..., Any], registry: ToolRegistry, session_bars: list[Bar]
) -> None:
    span = session_bars[:30]
    rng = max(b.h for b in span) - min(b.l for b in span)
    get = {
        "tool": "get_bars",
        "args": {"start": span[0].ts.isoformat(), "end": session_bars[30].ts.isoformat()},
    }
    reply = f"The first 30 bars covered a range of {rng:.2f} points; it went to 31337.25 once."
    turn = Assistant(scripted([json.dumps(get), _final(reply)]), registry).run("show bars")
    assert [f.token for f in turn.flags] == ["31337.25"]


def test_history_tool_output_grounds_numbers(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    history = [ChatMessage(role="tool", name="replay_strategy", content='{"net_usd": 77.25}')]
    turn = Assistant(scripted([_final("Earlier net was 77.25.")]), registry).run(
        "remind me", history=history
    )
    assert turn.flags == []


def test_api_turn_returns_a_valid_chat_reply(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    llm = scripted([REPLAY, _final("done")])
    raw = Assistant(llm, registry).turn(
        "Replay trend_pullback on 2025-03-14", [{"role": "user", "content": "hi"}]
    )
    reply = ChatReply.model_validate(raw)
    assert [m.role for m in reply.messages] == ["user", "tool", "assistant"]
    assert reply.ui_actions[0]["type"] == "backtest"


def test_second_strategy_proposal_in_one_reply_is_refused(
    scripted: Callable[..., Any], registry: ToolRegistry
) -> None:
    spec = {
        "name": "my_orb",
        "description": "opening range break",
        "entry": {"when": "close > or_high"},
    }
    propose = json.dumps({"tool": "propose_strategy", "args": {"spec": spec}})
    llm = scripted([propose, propose, propose, _final("Spec is in the window.")])
    turn = Assistant(llm, registry).run("write me an ORB strategy")
    assert [a["type"] for a in turn.ui_actions] == ["confirm_strategy"]
    assert [c.name for c in turn.tool_calls] == ["propose_strategy"]
