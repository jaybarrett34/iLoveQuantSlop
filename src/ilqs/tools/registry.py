"""One tool registry for every caller: function-calling providers, the MCP server, the API.

A ``Tool`` pairs a name and description with a Pydantic argument model (its JSON
schema is what models see) and a handler. ``ToolRegistry.call`` validates the
arguments, runs the handler, and always returns a ``ToolResult``: a bad
argument, a missing dependency or a handler crash becomes an ``E_TOOL_FAILED``
result the model can read and recover from, never an exception.

Report:
    Tool use and function calling with JSON schemas (M5). The same schemas are
    served to Claude through MCP and to function-calling providers directly, so
    every model sees identical tools.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from pydantic_core import to_jsonable_python

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error

_log = get_logger("tools.registry")


class ToolOutput(BaseModel):
    """What a handler may return to attach UI actions to its data.

    Handlers can also return any JSON-serializable value, which becomes ``data``.
    """

    data: Any = None
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)


class ToolResult(BaseModel):
    """Outcome of one tool call. ``ok=False`` carries an error code and message."""

    name: str
    ok: bool
    output: Any = None
    ui_actions: list[dict[str, Any]] = Field(default_factory=list)
    error_code: str | None = None
    error: str | None = None

    def for_model(self) -> dict[str, Any]:
        """The compact form shown back to the model (no UI actions)."""
        if self.ok:
            return {"ok": True, "output": self.output}
        return {"ok": False, "error_code": self.error_code, "error": self.error}


class ToolUnavailableError(IlqsError):
    """Raised by a handler whose backing capability is not wired in."""

    def __init__(self, tool: str, what: str) -> None:
        super().__init__(
            ErrorCode.E_TOOL_FAILED, f"{tool} is unavailable: {what} is not configured", tool=tool
        )


Handler = Callable[[Any], Any]


def _brief(e: ValidationError) -> str:
    """One-line summary of a validation error: ``field: message; ...``."""
    return "; ".join(f"{'.'.join(map(str, x['loc'])) or 'value'}: {x['msg']}" for x in e.errors())


@dataclass(frozen=True)
class Tool:
    """A callable tool.

    Attributes:
        name: Identifier models use (``[a-z_]+``).
        description: One or two sentences for the model.
        args_model: Pydantic model of the arguments; its JSON schema is published.
        handler: Called with a validated ``args_model`` instance.
    """

    name: str
    description: str
    args_model: type[BaseModel]
    handler: Handler

    def parameters(self) -> dict[str, Any]:
        """JSON schema of the arguments, with nested definitions inlined where possible."""
        return self.args_model.model_json_schema()

    def schema(self) -> dict[str, Any]:
        """Neutral function declaration: ``{name, description, parameters}``."""
        return {"name": self.name, "description": self.description, "parameters": self.parameters()}


class ToolRegistry:
    """Holds tools by name and calls them safely.

    Report:
        The single source of tool definitions (M5). ``schemas()`` is the function
        list given to models; ``call()`` is the only path by which a model's
        request reaches code.
    """

    def __init__(self, tools: list[Tool] | None = None) -> None:
        self._tools: dict[str, Tool] = {}
        for t in tools or []:
            self.register(t)

    def register(self, tool: Tool) -> None:
        """Add a tool. Names must be unique."""
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool name: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        """Look up a tool; ``KeyError`` when unknown."""
        return self._tools[name]

    def names(self) -> list[str]:
        """Registered tool names in registration order."""
        return list(self._tools)

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        """Neutral declarations (``name``, ``description``, ``parameters``) for every tool."""
        return [t.schema() for t in self._tools.values()]

    def openai_tools(self) -> list[dict[str, Any]]:
        """The same declarations in the OpenAI ``tools`` shape."""
        return [{"type": "function", "function": s} for s in self.schemas()]

    def _fail(self, name: str, message: str, **context: Any) -> ToolResult:
        log_error(_log, ErrorCode.E_TOOL_FAILED, message, tool=name, **context)
        return ToolResult(
            name=name, ok=False, error_code=str(ErrorCode.E_TOOL_FAILED), error=message
        )

    def call(self, name: str, args: Mapping[str, Any] | None = None) -> ToolResult:
        """Validate ``args`` and run the tool.

        Args:
            name: Tool name.
            args: Raw JSON-like arguments from the model.

        Returns:
            ``ToolResult``. Unknown tools, invalid arguments, unavailable
            capabilities and handler exceptions all give ``ok=False`` with
            ``error_code="E_TOOL_FAILED"``.
        """
        tool = self._tools.get(name)
        if tool is None:
            return self._fail(name, f"unknown tool: {name}. Available: {', '.join(self._tools)}")
        if args is not None and not isinstance(args, Mapping):
            return self._fail(name, "arguments must be a JSON object")
        try:
            parsed = tool.args_model.model_validate(dict(args or {}))
        except ValidationError as e:
            return self._fail(name, f"invalid arguments: {_brief(e)}")
        try:
            out = tool.handler(parsed)
        except ValidationError as e:
            return self._fail(name, f"invalid value: {_brief(e)}")
        except IlqsError as e:
            return self._fail(name, e.message, source_code=str(e.code))
        except Exception as e:  # handler bugs and dependency failures become data
            return self._fail(name, f"{type(e).__name__}: {e}")
        if isinstance(out, ToolOutput):
            data, actions = out.data, out.ui_actions
        else:
            data, actions = out, []
        try:
            data = to_jsonable_python(data)
        except Exception as e:
            return self._fail(name, f"output not serializable: {e}")
        return ToolResult(name=name, ok=True, output=data, ui_actions=to_jsonable_python(actions))
