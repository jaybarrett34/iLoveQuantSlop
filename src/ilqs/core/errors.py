"""Error codes. Every caught error is logged with one of these, never a bare string."""

from __future__ import annotations

from enum import StrEnum


class ErrorCode(StrEnum):
    E_CONFIG = "E_CONFIG"
    E_DATA_MISSING = "E_DATA_MISSING"
    E_DATA_INVALID = "E_DATA_INVALID"
    E_LOOKAHEAD = "E_LOOKAHEAD"
    E_PROVIDER_RATE_LIMIT = "E_PROVIDER_RATE_LIMIT"
    E_PROVIDER_TIMEOUT = "E_PROVIDER_TIMEOUT"
    E_PROVIDER_ERROR = "E_PROVIDER_ERROR"
    E_PARSE_SCHEMA = "E_PARSE_SCHEMA"
    E_HALLUCINATED_NUMBER = "E_HALLUCINATED_NUMBER"
    E_STRATEGY_INVALID = "E_STRATEGY_INVALID"
    E_GUARDRAIL_BLOCK = "E_GUARDRAIL_BLOCK"
    E_BROKER_REJECT = "E_BROKER_REJECT"
    E_BROKER_DISCONNECTED = "E_BROKER_DISCONNECTED"
    E_EXECUTION_DISABLED = "E_EXECUTION_DISABLED"
    E_ACCOUNT_FORBIDDEN = "E_ACCOUNT_FORBIDDEN"
    E_DUPLICATE_ORDER = "E_DUPLICATE_ORDER"
    E_TOOL_FAILED = "E_TOOL_FAILED"


class IlqsError(Exception):
    """Base exception carrying an error code and structured context."""

    def __init__(self, code: ErrorCode, message: str, **context: object) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.context = context
