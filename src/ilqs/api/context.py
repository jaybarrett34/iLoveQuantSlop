"""Per-app state shared by the routes: services, desk, assistant, market hub and backtest jobs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError
from starlette.requests import HTTPConnection

from ilqs.agents.assistant import Assistant
from ilqs.api.desk import Desk
from ilqs.api.fake_chat import DeskScriptProvider
from ilqs.api.model_settings import ModelSettingsView
from ilqs.api.schemas import BacktestRequest
from ilqs.api.services import Services
from ilqs.api.streams import BacktestJobs, MarketHub, RecordingRunner
from ilqs.broker.events import EventLog
from ilqs.core.artifacts import RunArtifacts, new_run_id
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import BracketOrder, StrategySpec
from ilqs.core.settings import Settings
from ilqs.data.features import latest_indicators
from ilqs.llm.base import LLMProvider
from ilqs.llm.calibration import IsotonicCalibrator, calibration_path
from ilqs.strategy.io import spec_to_yaml, validate_spec
from ilqs.tools.catalog import ToolDeps, build_registry
from ilqs.tools.mcp_server import lazy_notes_search

log = get_logger("api.context")

CALIBRATOR_NAME = "assistant"


def load_calibrator(settings: Settings) -> Callable[[float | None], float | None]:
    """Stated to calibrated confidence from ``cache/calibration/assistant.json``.

    With no fitted calibrator every value maps to None, which keeps auto-approve shut.
    """
    path = calibration_path(settings, CALIBRATOR_NAME)
    if not path.exists():
        return lambda _: None
    cal = IsotonicCalibrator()
    cal.load(path)

    def apply(conf: float | None) -> float | None:
        return None if conf is None else float(cal.apply([conf])[0])

    return apply


@dataclass
class AppContext:
    """Built once per app by ``create_app``."""

    services: Services
    desk: Desk
    hub: MarketHub
    jobs: BacktestJobs
    models: ModelSettingsView
    assistant: Any

    @classmethod
    def build(cls, services: Services, chat_provider: LLMProvider | None = None) -> AppContext:
        """Wire the desk, tools, assistant, hub and jobs around ``services``.

        Args:
            services: The app's services.
            chat_provider: Use this provider for every chat turn (tests script one).

        The desk logs to its own run folder, ``artifacts/<ts>-desk/``.
        """
        s = services.settings
        art = RunArtifacts(
            s.artifacts_dir,
            new_run_id("desk"),
            {"components": services.components, "live": services.live_broker},
        )
        desk = Desk(
            s,
            services.broker,
            services.market,
            services.live_broker,
            EventLog(art),
            load_calibrator(s),
            services.clock,
        )
        services.on_reconnect.append(desk.on_reconnect)
        jobs = BacktestJobs(services.runner, services.strategies, s.artifacts_dir)
        models = ModelSettingsView(services.registry, s)
        tools = build_registry(
            ToolDeps(
                bar_source=services.bars,
                indicators=latest_indicators,
                notes_search=lazy_notes_search(s),
                strategies=services.strategies,
                backtester=RecordingRunner(services.runner, jobs),
                broker=services.broker,
                validate_spec=validate_spec,
                max_qty=s.max_position,
            )
        )
        if chat_provider is None and services.fake:
            chat_provider = DeskScriptProvider(desk.quote)

        def lookup(name: str | None) -> LLMProvider:
            return chat_provider or models.provider(name)

        assistant = Assistant(lookup(None), tools, providers=lookup)
        return cls(services, desk, MarketHub(services.market, desk.on_bar), jobs, models, assistant)

    # ── ui actions ──────────────────────────────────────────────────────────

    def _ticket(self, a: dict[str, Any]) -> dict[str, Any]:
        try:
            ticket = BracketOrder.model_validate(a.get("ticket") or {})
            conf = a.get("confidence")
            view = self.desk.draft_ticket(ticket, confidence=conf if conf is not None else None)
        except (ValidationError, IlqsError) as e:
            code = e.code if isinstance(e, IlqsError) else ErrorCode.E_GUARDRAIL_BLOCK
            log_error(log, code, "ticket action dropped", detail=str(e)[:300])
            return {"type": "error", "error_code": str(code), "message": str(e)[:300]}
        return view.model_dump(mode="json")

    def _backtest(self, a: dict[str, Any]) -> dict[str, Any]:
        if a.get("run_id") and self.jobs.known(str(a["run_id"])):
            return a
        req = BacktestRequest.model_validate(
            {**a, "strategy": a.get("strategy") or "trend_pullback"}
        )
        return {**a, "run_id": self.jobs.create(req)}

    @staticmethod
    def _confirm(a: dict[str, Any]) -> dict[str, Any]:
        try:
            spec = StrategySpec.model_validate(a.get("spec") or {})
        except ValidationError:
            return a
        return {**a, "yaml": spec_to_yaml(spec)}

    def resolve_actions(self, actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Make every ui_action ready for the app.

        Tickets are drafted on the desk (guardrail verdict attached, never
        sent unless auto-approve releases them), backtests get a streamable
        run id, and strategy proposals carry their YAML.
        """
        handlers = {
            "ticket": self._ticket,
            "backtest": self._backtest,
            "confirm_strategy": self._confirm,
        }
        return [handlers.get(str(a.get("type")), lambda x: x)(a) for a in actions]


def ctx(conn: HTTPConnection) -> AppContext:
    """FastAPI dependency: the app's context (works for HTTP and WebSocket)."""
    value: AppContext = conn.app.state.ctx
    return value
