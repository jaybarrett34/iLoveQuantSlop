"""The desk assistant: one chat turn over any provider and the shared tool registry.

A turn is: system prompt + history + user text, then up to ``max_tool_calls``
tool calls, then a final reply. Tool calls reach code three ways, and all
three end up as the same ``ToolCallRecord``s and ``ui_actions``:

1. Native function calling: the provider returns ``LLMResult.tool_calls``
   (``{"id", "name", "arguments"}``); the assistant runs them.
2. The JSON action protocol, for providers without native tools (and
   ``FakeProvider``): the model replies ``{"tool": ..., "args": ...}`` or
   ``{"final": ...}``.
3. External: ``claude -p`` runs our tools itself through the MCP server, which
   appends each call to a ``ToolJournal``; the assistant reads the new rows.

Backtest requests are routed by ``route_backtest``. When a deterministic rule
decided the mode (explicit words or context), a backtest tool call for the
other mode is rewritten to the routed tool before it runs, so the mode shown
in the Backtest view always matches what the user asked for.

The model only narrates numbers. After the turn, every number in the reply is
checked against the tool outputs and the user's text (``agents.numbers``,
which also runs ``llm.checks.numbers_check`` over any bars fetched); each
unsupported one becomes an ``E_HALLUCINATED_NUMBER`` flag on the result.

Report:
    The agent loop (M5: tool use, function calling, ReAct-style workflow with
    a hard step cap) with grounding (M6: numbers are code, the model narrates).
    Every call, its arguments, its outcome and the flags are returned as data
    and logged, which the agent evaluation counts (tool-call success, steps,
    latency).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from ilqs.agents.models import ChatMessage, NumberFlag, ToolCallRecord, TurnResult
from ilqs.agents.numbers import grounding_flags, window_from_outputs
from ilqs.agents.prompts import (
    ACTION_PROTOCOL,
    ASSISTANT_SYSTEM,
    FINAL_NUDGE,
    ROUTE_HINT,
    SCOPE_HINTS,
    TURN_PROMPT,
)
from ilqs.agents.router import RouteDecision, decide_backtest_route, is_backtest_request
from ilqs.core.errors import ErrorCode
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import LLMRequest, LLMResult, LLMStatus
from ilqs.core.settings import Settings
from ilqs.llm.base import LLMProvider, extract_json
from ilqs.tools.catalog import ToolDeps, build_registry
from ilqs.tools.journal import ToolJournal
from ilqs.tools.registry import ToolRegistry, ToolResult

_log = get_logger("agents.assistant")

MAX_TOOL_CALLS = 6
TOOL_TEXT_LIMIT = 12_000  # characters of one tool result shown back to the model
LIMIT_REPLY = "I reached the tool limit for this turn before finishing. Ask me to continue."
ERROR_REPLY = "The model is unavailable right now ({status}). Nothing was run."
BACKTEST_TOOLS = {"prior_data": "replay_strategy", "monte_carlo": "run_monte_carlo"}
CARRIED_ARGS = ("strategy", "seed")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")

ProviderLookup = Callable[[str | None], LLMProvider]


#: Tools whose result opens a window for the human; the second call in one reply is refused.
ONCE_PER_TURN = frozenset({"propose_strategy"})


class _Call:
    """A tool request from the model: id, name, arguments."""

    def __init__(self, id_: str, name: str, args: Any) -> None:
        self.id = id_
        self.name = name
        self.args = args if isinstance(args, dict) else {}


ProgressSink = Callable[[dict[str, Any]], None]


def _emit(
    sink: ProgressSink | None,
    stage: str,
    name: str | None = None,
    ok: bool | None = None,
    step: int = 0,
) -> None:
    if sink is None:
        return
    try:
        sink({"stage": stage, "name": name, "ok": ok, "step": step})
    except Exception:  # a broken UI sink must never break the turn
        _log.debug("progress sink failed", exc_info=True)


def _native_calls(res: LLMResult, start: int) -> list[_Call]:
    out = []
    for i, c in enumerate(res.tool_calls):
        args = c.get("arguments", c.get("args", {}))
        out.append(_Call(str(c.get("id") or f"call_{start + i}"), str(c.get("name", "")), args))
    return out


def _parse_action(text: str, start: int) -> tuple[_Call | None, str | None]:
    """``(tool call, None)``, ``(None, final text)`` or ``(None, None)`` for plain text."""
    obj = extract_json(text)
    if obj is None:
        return None, None
    if isinstance(obj.get("tool"), str):
        return _Call(f"call_{start}", obj["tool"], obj.get("args") or {}), None
    if isinstance(obj.get("final"), str):
        return None, obj["final"]
    return None, None


class Assistant:
    """Runs chat turns.

    Args:
        provider: The model (any ``LLMProvider``).
        registry: The desk tools (``ilqs.tools.catalog.build_registry``).
        max_tool_calls: Hard cap on tool calls per turn.
        journal: Where an MCP-served provider records its own tool calls.
        router_provider: Optional LLM for backtest-mode tie-breaks.
        providers: Optional lookup used by ``turn`` when the app names a model.

    Report:
        The orchestrator in PRD 4.6. It owns the loop and the checks; the model
        owns only the wording.
    """

    def __init__(
        self,
        provider: LLMProvider,
        registry: ToolRegistry,
        max_tool_calls: int = MAX_TOOL_CALLS,
        journal: ToolJournal | None = None,
        router_provider: LLMProvider | None = None,
        providers: ProviderLookup | None = None,
    ) -> None:
        self.provider = provider
        self.registry = registry
        self.max_tool_calls = max_tool_calls
        self.journal = journal
        self.router_provider = router_provider
        self.providers = providers

    # ── API protocol ────────────────────────────────────────────────────────

    def turn(
        self,
        text: str,
        history: list[dict[str, str]],
        model: str | None = None,
        context: Mapping[str, Any] | None = None,
        on_event: ProgressSink | None = None,
    ) -> dict[str, Any]:
        """``ilqs.api.protocols.Assistant``: one turn as ``{messages, tool_calls, ui_actions}``."""
        provider = self.providers(model) if (self.providers and model) else self.provider
        msgs = [ChatMessage.model_validate(m) for m in history if m.get("role") != "system"]
        return self.run(text, msgs, context, provider=provider, on_event=on_event).to_api()

    # ── the loop ────────────────────────────────────────────────────────────

    def run(
        self,
        text: str,
        history: Sequence[ChatMessage] = (),
        context: Mapping[str, Any] | None = None,
        provider: LLMProvider | None = None,
        on_event: ProgressSink | None = None,
    ) -> TurnResult:
        """One chat turn.

        Args:
            text: What the user typed.
            history: Earlier messages, oldest first.
            context: App state shown to the model and the router (e.g. ``{"date": ...}``).
            provider: Overrides the default provider for this turn.
            on_event: Called with ``{"stage", "name", "ok", "step"}`` as the turn runs
                (thinking, tool_start, tool_done), so a UI can show progress. The reply
                text itself is not token-streamed: ``claude -p`` returns it whole.

        Returns:
            The turn. Provider failures are returned as ``status="provider_error"``,
            never raised.
        """
        llm = provider or self.provider
        route = (
            decide_backtest_route(text, context, self.router_provider)
            if is_backtest_request(text)
            else None
        )
        turn = TurnResult(messages=[ChatMessage(role="user", content=text)], route=route)
        transcript = [*history, *turn.messages]
        while True:
            at_limit = len(turn.tool_calls) >= self.max_tool_calls
            offset = self.journal.offset() if self.journal else 0
            _emit(on_event, "thinking", step=turn.rounds + 1)
            res = llm.complete(self._request(llm, transcript, route, context, at_limit))
            turn.rounds += 1
            if res.status not in (LLMStatus.OK, LLMStatus.PARSE_ERROR):
                turn.status, turn.error_code = "provider_error", res.error_code
                log_error(
                    _log,
                    ErrorCode.E_PROVIDER_ERROR,
                    "assistant turn failed",
                    status=str(res.status),
                    detail=res.error_detail,
                )
                return self._finish(
                    turn, text, history, context, ERROR_REPLY.format(status=res.status)
                )
            self._read_journal(turn, offset)
            calls = _native_calls(res, len(turn.tool_calls))
            final: str | None = None
            if not calls:
                call, final = _parse_action(res.text, len(turn.tool_calls))
                calls = [call] if call else []
            if not calls:
                return self._finish(turn, text, history, context, final or res.text.strip())
            if at_limit:
                turn.status = "tool_limit"
                return self._finish(turn, text, history, context, LIMIT_REPLY)
            for call in calls[: self.max_tool_calls - len(turn.tool_calls)]:
                _emit(on_event, "tool_start", call.name, step=turn.rounds)
                msg = self._execute(turn, call, route, context, text)
                last = turn.tool_calls[-1]
                _emit(on_event, "tool_done", last.name, ok=last.ok, step=turn.rounds)
                turn.messages.append(msg)
                transcript.append(msg)

    # ── pieces ──────────────────────────────────────────────────────────────

    def _request(
        self,
        llm: LLMProvider,
        transcript: Sequence[ChatMessage],
        route: RouteDecision | None,
        context: Mapping[str, Any] | None,
        at_limit: bool,
    ) -> LLMRequest:
        system = ASSISTANT_SYSTEM
        tools: list[dict[str, Any]] = []
        if not at_limit:
            if llm.supports_tools:
                tools = self.registry.schemas()
            else:
                schemas = json.dumps(self.registry.schemas(), separators=(",", ":"))
                system += "\n" + ACTION_PROTOCOL.substitute(tools=schemas)
        head = ""
        ctx = dict(context or {})
        scope = str(ctx.pop("scope", "desk"))
        head += SCOPE_HINTS.get(scope, "")
        if ctx:
            context = ctx
            head += f"<<<desk context>>>\n{json.dumps(dict(context), default=str)}\n"
            head += "<<<end desk context>>>\n"
        if route is not None:
            head += ROUTE_HINT.substitute(mode=route.mode, reason=route.reason)
        prompt = TURN_PROMPT.substitute(
            context=head,
            transcript="\n".join(self._render(m) for m in transcript),
            nudge=FINAL_NUDGE if at_limit else "",
        )
        return LLMRequest(system=system, prompt=prompt, tools=tools, tag="assistant")

    @staticmethod
    def _render(m: ChatMessage) -> str:
        if m.role == "tool":
            body = m.content
            if len(body) > TOOL_TEXT_LIMIT:
                body = body[:TOOL_TEXT_LIMIT] + " ...[truncated]"
            return f"[tool {m.name}] {body}"
        return f"[{m.role}] {m.content}"

    def _reroute(
        self,
        call: _Call,
        route: RouteDecision | None,
        context: Mapping[str, Any] | None,
        text: str,
    ) -> tuple[str, dict[str, Any], str | None]:
        """Swap a backtest tool for the routed one when a firm rule decided the mode."""
        wanted = BACKTEST_TOOLS.get(route.mode) if route and route.firm else None
        if wanted is None or call.name not in BACKTEST_TOOLS.values() or call.name == wanted:
            return call.name, call.args, None
        args = {k: call.args[k] for k in CARRIED_ARGS if k in call.args}
        if wanted == "replay_strategy":
            iso = ISO_DATE.search(text)
            date = (context or {}).get("date") or (iso.group(0) if iso else None)
            if date:
                args["date"] = str(date)
        return wanted, args, call.name

    def _execute(
        self,
        turn: TurnResult,
        call: _Call,
        route: RouteDecision | None,
        context: Mapping[str, Any] | None,
        text: str,
    ) -> ChatMessage:
        name, args, rerouted_from = self._reroute(call, route, context, text)
        if name in ONCE_PER_TURN and any(t.name == name and t.ok for t in turn.tool_calls):
            # One confirm window per reply: a repeat would reopen it and invite a double save.
            note = {"ok": False, "error": f"{name} already shown this reply; stop and wait."}
            return ChatMessage(
                role="tool", content=json.dumps(note), name=name, tool_call_id=call.id
            )
        result = self.registry.call(name, args)
        self._record(turn, call.id, name, args, result, rerouted_from=rerouted_from)
        content = json.dumps(result.for_model(), default=str)
        return ChatMessage(role="tool", content=content, name=name, tool_call_id=call.id)

    def _record(
        self,
        turn: TurnResult,
        id_: str,
        name: str,
        args: dict[str, Any],
        result: ToolResult,
        external: bool = False,
        rerouted_from: str | None = None,
    ) -> None:
        turn.tool_calls.append(
            ToolCallRecord(
                id=id_,
                name=name,
                args=args,
                ok=result.ok,
                output=result.output,
                error_code=result.error_code,
                error=result.error,
                external=external,
                rerouted_from=rerouted_from,
            )
        )
        for action in result.ui_actions:
            turn.ui_actions.append(self._enrich(action, name, args))

    @staticmethod
    def _enrich(action: dict[str, Any], tool: str, args: dict[str, Any]) -> dict[str, Any]:
        """Add what the app needs to restream a backtest (strategy, seed, date, runs)."""
        if action.get("type") != "backtest":
            return dict(action)
        extra = {k: args[k] for k in ("strategy", "seed", "date", "runs") if k in args}
        return {**extra, **action, "tool": tool}

    def _read_journal(self, turn: TurnResult, offset: int) -> None:
        if self.journal is None:
            return
        rows, _ = self.journal.read_since(offset)
        for name, args, result in rows:
            self._record(turn, f"ext_{len(turn.tool_calls)}", name, args, result, external=True)

    def _finish(
        self,
        turn: TurnResult,
        text: str,
        history: Sequence[ChatMessage],
        context: Mapping[str, Any] | None,
        reply: str,
    ) -> TurnResult:
        turn.final_text = reply
        turn.messages.append(ChatMessage(role="assistant", content=reply))
        outputs = [(t.name, t.output) for t in turn.tool_calls if t.ok]
        earlier = [m.content for m in history if m.role in ("user", "tool")]
        sources: list[Any] = [text, dict(context or {}), *earlier, *(o for _, o in outputs)]
        flags = grounding_flags(reply, sources, window_from_outputs(outputs))
        turn.flags = [NumberFlag(token=f) for f in flags]
        if flags:
            log_error(
                _log, ErrorCode.E_HALLUCINATED_NUMBER, "ungrounded numbers in reply", tokens=flags
            )
        _log.info(
            "assistant turn",
            rounds=turn.rounds,
            tool_calls=len(turn.tool_calls),
            status=turn.status,
            flags=len(flags),
        )
        return turn


def build_assistant(settings: Settings, registry: ToolRegistry | None = None) -> Assistant:
    """An ``Assistant`` over the configured model registry.

    Args:
        settings: Paths and model choices.
        registry: The wired desk tools. Defaults to a registry with no backends,
            whose tools answer "unavailable" until the composition root wires them.

    Returns:
        The assistant; ``turn(model=...)`` picks the provider by registry name.
    """
    from ilqs.llm.registry import ProviderRegistry

    models = ProviderRegistry(settings)
    tools = registry or build_registry(ToolDeps(max_qty=settings.max_position))
    return Assistant(models.get(), tools, providers=models.get)
