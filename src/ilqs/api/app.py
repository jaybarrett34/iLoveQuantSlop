"""The FastAPI app: ``create_app`` for tests and ``main`` for ``ilqs serve``.

Errors are data: every ``IlqsError`` becomes ``{"error_code", "message", "context"}``
with an HTTP status chosen from its code, and is logged with that code.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ilqs.api.context import AppContext
from ilqs.api.routes import backtest, chat, content, desk, voice
from ilqs.api.schemas import ErrorBody
from ilqs.api.services import Services, build_services
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import configure, get_logger, log_error
from ilqs.core.settings import Settings, get_settings
from ilqs.llm.base import LLMProvider

log = get_logger("api.app")

STATUS: dict[ErrorCode, int] = {
    ErrorCode.E_DATA_MISSING: 404,
    ErrorCode.E_DATA_INVALID: 422,
    ErrorCode.E_STRATEGY_INVALID: 422,
    ErrorCode.E_CONFIG: 400,
    ErrorCode.E_GUARDRAIL_BLOCK: 409,
    ErrorCode.E_DUPLICATE_ORDER: 409,
    ErrorCode.E_EXECUTION_DISABLED: 403,
    ErrorCode.E_ACCOUNT_FORBIDDEN: 403,
    ErrorCode.E_BROKER_REJECT: 502,
    ErrorCode.E_BROKER_DISCONNECTED: 503,
}


def error_response(e: IlqsError) -> JSONResponse:
    """The JSON body and status for one caught error."""
    context = {
        k: v if isinstance(v, str | int | float | bool | None) else str(v)
        for k, v in e.context.items()
    }
    body = ErrorBody(error_code=str(e.code), message=e.message, context=context)
    return JSONResponse(body.model_dump(), status_code=STATUS.get(e.code, 500))


def create_app(
    settings: Settings | None = None,
    services: Services | None = None,
    chat_provider: LLMProvider | None = None,
) -> FastAPI:
    """Build the app around ``services`` (built from ``settings`` when not given).

    Args:
        settings: App settings; ``get_settings()`` by default.
        services: Pre-built services (tests inject brokers and feeds).
        chat_provider: Provider used for every chat turn (tests script a fake one).

    Returns:
        The FastAPI app. Run it on ``settings.api_host:api_port`` (127.0.0.1:8765).
    """
    svc = services or build_services(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        await app.state.ctx.hub.stop()

    app = FastAPI(title="iLoveQuantSlop", version="0.1.0", lifespan=lifespan)
    app.state.ctx = AppContext.build(svc, chat_provider)
    app.add_middleware(
        CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
    )

    @app.exception_handler(IlqsError)
    async def on_ilqs_error(request: Request, e: IlqsError) -> JSONResponse:
        log_error(log, e.code, e.message, path=request.url.path)
        return error_response(e)

    @app.exception_handler(FileNotFoundError)
    async def on_missing(request: Request, e: FileNotFoundError) -> JSONResponse:
        name = Path(str(e)).stem
        return error_response(IlqsError(ErrorCode.E_DATA_MISSING, "not found", name=name))

    for module in (desk, chat, backtest, content, voice):
        app.include_router(module.router)
    return app


def main(host: str | None = None, port: int | None = None) -> None:
    """Serve the API with uvicorn (``ilqs serve``)."""
    import uvicorn

    s = get_settings()
    configure(s.log_dir)
    uvicorn.run(
        create_app(s), host=host or s.api_host, port=port or s.api_port, log_level="warning"
    )
