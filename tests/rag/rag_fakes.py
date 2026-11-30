"""Tiny corpus and scripted providers for tests/rag (unique module name).

The five notes are short and topically distinct, so the right note for each
question is known by hand.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import LLMProvider, ProviderFailure
from ilqs.rag.corpus import Note

NOTES: dict[str, str] = {
    "01-topstep": (
        "# Topstep rules\n\n"
        "The combine has a daily loss limit of one thousand dollars and a trailing "
        "maximum drawdown. Breaking the daily loss limit ends the trading day.\n\n"
        "## Consistency\n\n"
        "The consistency rule caps the share of profit that one day may contribute."
    ),
    "02-vwap": (
        "# VWAP trend\n\n"
        "Price above the volume weighted average price in the morning tends to keep "
        "trending. The VWAP slope filter removes flat sessions."
    ),
    "03-fvg": (
        "# Fair value gaps\n\n"
        "A fair value gap is a three bar imbalance. Gap continuation did not replicate "
        "on other micro index futures such as MES and MYM."
    ),
    "04-overnight": (
        "# Overnight session\n\n"
        "Globex hours are thin. Overnight range rarely predicts the regular session "
        "direction, though it does carry volatility information."
    ),
    "05-brackets": (
        "# Protective bracket\n\n"
        "Every entry carries a stop loss and a take profit at the broker, so the "
        "position is protected even if the app goes offline."
    ),
}


def tiny_notes() -> list[Note]:
    """The five notes as ``Note`` objects, sorted by id."""
    return [Note(id=k, title=v.splitlines()[0].lstrip("# "), text=v) for k, v in NOTES.items()]


class ScriptProvider(LLMProvider):
    """Answers with ``reply(request)``; records every request."""

    name = "script"

    def __init__(self, reply: Callable[[LLMRequest], str]) -> None:
        super().__init__("script-1")
        self.reply = reply
        self.requests: list[LLMRequest] = []

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        self.requests.append(req)
        return self.reply(req), {}


class DownProvider(LLMProvider):
    """Always fails in transport."""

    name = "down"

    def __init__(self) -> None:
        super().__init__("down-1")

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        raise ProviderFailure(LLMStatus.PROVIDER_ERROR, ErrorCode.E_PROVIDER_ERROR, "down")


CHUNK_ID = re.compile(r"<<<chunk id=(\S+) ")


def prompt_chunk_ids(req: LLMRequest) -> list[str]:
    """Chunk ids placed in an answer prompt, in order."""
    return CHUNK_ID.findall(req.prompt)
