"""Fixtures for tests/eval: small builders for call records, labels and configs."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from ilqs.core.models import Direction, LLMStatus, WindowLabel
from ilqs.eval.config import ExperimentConfig
from ilqs.eval.records import CallRecord

CONFIGS = Path(__file__).resolve().parents[2] / "configs"


@pytest.fixture
def make_record() -> Callable[..., CallRecord]:
    """``make_record("w1", "up", confidence=0.7, framing="table", ...)``: one OK market call."""

    def make(
        window_id: str, direction: str | None, confidence: float = 0.6, **kw: object
    ) -> CallRecord:
        fields: dict[str, object] = {
            "window_id": window_id,
            "provider": "fake",
            "model": "fake-1",
            "strategy": "cot",
            "framing": "table",
            "status": LLMStatus.OK,
            "direction": None if direction is None else Direction(direction),
            "confidence": confidence,
            **kw,
        }
        return CallRecord.model_validate(fields)

    return make


@pytest.fixture
def make_label() -> Callable[..., WindowLabel]:
    """``make_label("w1", move_points)``: a label whose direction follows the move's sign."""

    def make(window_id: str, move: float, vol: float | None = None) -> WindowLabel:
        d = Direction.UP if move > 0 else Direction.DOWN if move < 0 else Direction.FLAT
        return WindowLabel(
            window_id=window_id,
            horizon_minutes=15,
            direction=d,
            move_points=move,
            realized_vol_next_hour=vol,
        )

    return make


@pytest.fixture
def config_named() -> Callable[[str], ExperimentConfig]:
    """``config_named("smoke")`` loads ``configs/smoke.yaml``."""
    return lambda name: ExperimentConfig.from_yaml(CONFIGS / f"{name}.yaml")
