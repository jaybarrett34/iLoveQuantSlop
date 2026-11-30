"""Call records: one row per LLM call, stored as JSON lines, joined to window labels.

Report:
    Every model answer the evaluation uses, including failures, is kept as a
    row here (STYLE.md: failures are data). A parse error is a row with
    ``status="parse_error"`` and is counted in the results, never dropped.
    Artifact: ``artifacts/<run_id>/calls.jsonl`` and ``calls.csv``.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

from ilqs.core.models import MNQ, Direction, InstrumentSpec, LLMResult, LLMStatus, WindowLabel

ARM_MAIN = "main"


class CallRecord(BaseModel):
    """One LLM call made by the evaluation.

    ``direction`` and ``confidence`` are set for market-call arms; ``answer``
    holds the parsed answer of side arms (a year for the date probe, ``high`` or
    ``low`` for the volatility test).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    window_id: str
    arm: str = ARM_MAIN
    provider: str
    model: str
    strategy: str
    framing: str
    sample_idx: int = 0
    status: LLMStatus
    direction: Direction | None = None
    confidence: float | None = None
    answer: str | None = None
    latency_ms: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    cached: bool = False
    error_code: str | None = None

    @property
    def ok(self) -> bool:
        """True when the call returned a parsed, usable answer."""
        return self.status is LLMStatus.OK

    @property
    def is_directional(self) -> bool:
        """True for an OK call of up or down (a flat call is an abstention)."""
        return self.ok and self.direction in (Direction.UP, Direction.DOWN)

    @classmethod
    def from_market_call(
        cls,
        result: LLMResult,
        *,
        window_id: str,
        arm: str,
        strategy: str,
        framing: str,
        sample_idx: int = 0,
    ) -> CallRecord:
        """Build a record from a provider result validated against ``MarketCall``.

        Args:
            result: The provider's result; ``parsed`` holds the MarketCall fields when OK.
            window_id: Window the call was made on.
            arm: Experiment arm name.
            strategy: Prompt strategy.
            framing: Data framing.
            sample_idx: Repeat index for self-consistency.

        Returns:
            The record. An OK result without a parsed body becomes a parse error.
        """
        parsed = result.parsed or {}
        status = result.status
        direction: Direction | None = None
        confidence: float | None = None
        if status is LLMStatus.OK:
            try:
                direction = Direction(parsed["direction"])
                confidence = float(parsed["confidence"])
            except (KeyError, ValueError, TypeError):
                status = LLMStatus.PARSE_ERROR
        return cls._from_result(
            result,
            window_id=window_id,
            arm=arm,
            strategy=strategy,
            framing=framing,
            sample_idx=sample_idx,
            status=status,
            direction=direction,
            confidence=confidence,
        )

    @classmethod
    def from_answer(
        cls,
        result: LLMResult,
        answer: str | None,
        *,
        window_id: str,
        arm: str,
        strategy: str = "-",
        framing: str = "-",
        sample_idx: int = 0,
    ) -> CallRecord:
        """Build a record for a side arm whose answer was parsed from free text.

        Args:
            result: The provider's result.
            answer: The parsed answer, or None when parsing failed.
            window_id: Window the call was made on.
            arm: Experiment arm name.
            strategy: Prompt strategy label.
            framing: Framing label.
            sample_idx: Repeat index.

        Returns:
            The record; an OK result with no parsed answer becomes a parse error.
        """
        status = result.status
        if status is LLMStatus.OK and answer is None:
            status = LLMStatus.PARSE_ERROR
        return cls._from_result(
            result,
            window_id=window_id,
            arm=arm,
            strategy=strategy,
            framing=framing,
            sample_idx=sample_idx,
            status=status,
            answer=answer if status is LLMStatus.OK else None,
        )

    @classmethod
    def _from_result(cls, result: LLMResult, *, status: LLMStatus, **fields: object) -> CallRecord:
        code = result.error_code
        if status is LLMStatus.PARSE_ERROR and code is None:
            code = "E_PARSE_SCHEMA"
        return cls.model_validate(
            {
                **fields,
                "provider": result.provider,
                "model": result.model,
                "status": status,
                "latency_ms": result.latency_ms,
                "tokens_in": result.tokens_in,
                "tokens_out": result.tokens_out,
                "cached": result.cached,
                "error_code": code,
            }
        )


M = TypeVar("M", bound=BaseModel)


class JsonlStore(Generic[M]):
    """Append-only JSON-lines file of one Pydantic model type. Thread safe for appends."""

    def __init__(self, path: Path, model: type[M]) -> None:
        self.path = path
        self.model = model
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, item: M) -> None:
        """Append one row and flush it to disk."""
        line = item.model_dump_json() + "\n"
        with self._lock, self.path.open("a") as f:
            f.write(line)

    def extend(self, items: Iterable[M]) -> None:
        """Append several rows."""
        for item in items:
            self.append(item)

    def load(self) -> list[M]:
        """Read every row back, validated. A missing file is an empty store."""
        if not self.path.exists():
            return []
        with self.path.open() as f:
            return [self.model.model_validate_json(line) for line in f if line.strip()]


def record_store(path: Path) -> JsonlStore[CallRecord]:
    """A JSONL store of ``CallRecord`` rows at ``path``."""
    return JsonlStore(path, CallRecord)


def sign(direction: Direction | None) -> int:
    """+1 for up, -1 for down, 0 for flat or missing."""
    return {Direction.UP: 1, Direction.DOWN: -1}.get(direction, 0) if direction else 0


def is_hit(direction: Direction | None, move_points: float) -> bool:
    """A directional call hits when the realized move has the same sign. Flat never hits."""
    s = sign(direction)
    return s != 0 and s * move_points > 0


def pnl_ticks(direction: Direction | None, move_points: float, spec: InstrumentSpec = MNQ) -> float:
    """Net ticks of one round turn in the called direction over the label horizon.

    Args:
        direction: The call. Flat or missing means no trade and 0 ticks.
        move_points: Realized close-to-close move over the horizon, in points.
        spec: Instrument; MNQ costs 2.77 ticks per round turn.

    Returns:
        Gross ticks minus the round-turn cost, or 0.0 for no trade.
    """
    s = sign(direction)
    if s == 0:
        return 0.0
    return s * move_points / spec.tick_size - spec.cost_ticks_round_turn


def label_index(labels: Iterable[WindowLabel]) -> dict[str, WindowLabel]:
    """Index labels by window id."""
    return {lab.window_id: lab for lab in labels}


def join_labels(
    records: Sequence[CallRecord], labels: Mapping[str, WindowLabel]
) -> list[tuple[CallRecord, WindowLabel]]:
    """Pair each record with its window's label; records without a label are dropped.

    Args:
        records: Call records.
        labels: Labels by window id.

    Returns:
        (record, label) pairs in record order.
    """
    return [(r, labels[r.window_id]) for r in records if r.window_id in labels]
