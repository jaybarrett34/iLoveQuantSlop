"""Content routes: strategies, results, labels, the rubric and notes, and model settings."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from ilqs.api.context import AppContext, ctx
from ilqs.api.fallbacks.stores import safe_name
from ilqs.api.schemas import (
    ChooseAccountRequest,
    ClaudeStatus,
    ConnectionsResponse,
    GenerateReviewsRequest,
    GenerateReviewsResult,
    LabelExportResult,
    LabelRows,
    LabelSaveRequest,
    LabelSaveResult,
    LabelSets,
    ModelSettings,
    ModelSettingsUpdate,
    NoteRef,
    NotesResponse,
    OfflineState,
    ProjectXAccount,
    ProjectXAccounts,
    ProjectXStatus,
    ResultsList,
    ReviewQueue,
    RubricResponse,
    SaveStrategyRequest,
    SaveStrategyResponse,
    StrategyDoc,
    StrategyList,
    SwitchRequest,
)
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.labels.rubric import DIMENSIONS
from ilqs.labels.store import note_titles
from ilqs.strategy.io import spec_from_yaml, spec_to_yaml

router = APIRouter()
Ctx = Annotated[AppContext, Depends(ctx)]


# ── strategies ───────────────────────────────────────────────────────────────


@router.get("/strategies", response_model=StrategyList)
def list_strategies(c: Ctx) -> StrategyList:
    """Every saved strategy as spec plus YAML."""
    specs = c.services.strategies.list()
    return StrategyList(strategies=[StrategyDoc(spec=s, yaml=spec_to_yaml(s)) for s in specs])


@router.get("/strategies/{name}", response_model=StrategyDoc)
def get_strategy(name: str, c: Ctx) -> StrategyDoc:
    """One strategy as a spec and as YAML."""
    spec = c.services.strategies.get(safe_name(name, "strategy"))
    return StrategyDoc(spec=spec, yaml=spec_to_yaml(spec))


@router.post("/strategies", response_model=SaveStrategyResponse)
def save_strategy(req: SaveStrategyRequest, c: Ctx) -> SaveStrategyResponse:
    """The human's Confirm: validate the spec (object or YAML) and write ``<name>.yml``."""
    spec = spec_from_yaml(req.yaml) if req.yaml else req.spec
    if spec is None:
        raise IlqsError(ErrorCode.E_STRATEGY_INVALID, "send spec or yaml")
    path = str(c.services.strategies.save(spec))
    c.desk.events.emit("strategy_saved", name=spec.name, path=path)
    return SaveStrategyResponse(
        ok=True, name=spec.name, path=path, spec=spec, yaml=spec_to_yaml(spec)
    )


# ── results ──────────────────────────────────────────────────────────────────


@router.get("/results", response_model=ResultsList)
def list_results(c: Ctx) -> ResultsList:
    """Names of ``results/*.json``."""
    return ResultsList(results=c.services.results.names())


@router.get("/results/{name}")
def get_result(name: str, c: Ctx) -> dict[str, Any]:
    """One result file, as written by the eval runner."""
    return c.services.results.get(name)


# ── labels ───────────────────────────────────────────────────────────────────


def _export(c: AppContext) -> LabelExportResult:
    out = c.services.labels.export()
    c.desk.events.emit("labels_exported", path=out["path"])
    return LabelExportResult(ok=True, path=str(out["path"]))


@router.get("/labels", response_model=LabelSets)
def label_sets(c: Ctx) -> LabelSets:
    """Label set names."""
    return LabelSets(sets=c.services.labels.sets())


@router.post("/labels/export", response_model=LabelExportResult)
def export_labels(c: Ctx) -> LabelExportResult:
    """Write ``results/labels_summary.json``."""
    return _export(c)


@router.post("/export/labels", response_model=LabelExportResult)
def export_labels_alias(c: Ctx) -> LabelExportResult:
    """Same as ``POST /labels/export`` (the path the Labels tab calls)."""
    return _export(c)


@router.get("/labels/{set_name}", response_model=LabelRows)
def read_labels(set_name: str, c: Ctx) -> LabelRows:
    """One label set's CSV rows, sorted by id."""
    return LabelRows(set=set_name, rows=c.services.labels.read(set_name))


@router.post("/labels/{set_name}", response_model=LabelSaveResult)
def save_label(set_name: str, req: LabelSaveRequest, c: Ctx) -> LabelSaveResult:
    """Insert or replace one row (``{"row": {...}}``) by its id column."""
    n = c.services.labels.save_row(set_name, req.row)
    path = c.services.settings.labels_dir / f"{set_name}.csv"
    c.desk.events.emit("label_saved", set=set_name, rows=n)
    return LabelSaveResult(ok=True, rows=n, path=str(path))


@router.get("/rubric", response_model=RubricResponse)
def rubric() -> RubricResponse:
    """The review rubric, the same one the LLM judge uses."""
    return RubricResponse(dimensions=list(DIMENSIONS))


@router.get("/reviews/queue", response_model=ReviewQueue)
def review_queue(c: Ctx) -> ReviewQueue:
    """Trade reviews waiting for a human score, in queue order."""
    return ReviewQueue(items=c.services.labels.queue())


@router.get("/notes", response_model=NotesResponse)
def notes(c: Ctx) -> NotesResponse:
    """Research notes that a question may cite (id and title)."""
    return NotesResponse(notes=[NoteRef(**n) for n in note_titles(c.services.settings.notes_dir)])


# ── models and offline mode ──────────────────────────────────────────────────


@router.get("/settings/models", response_model=ModelSettings)
def models(c: Ctx) -> ModelSettings:
    """Chat models, the active one, and the offline switch."""
    return c.models.view()


@router.post("/settings/models", response_model=ModelSettings)
def update_models(req: ModelSettingsUpdate, c: Ctx) -> ModelSettings:
    """Add an OpenAI-compatible model, pick the active one, or flip offline mode."""
    out = c.models.update(req)
    c.desk.events.emit("model_settings", active=out.active, offline=out.offline)
    return out


@router.post("/settings/offline", response_model=OfflineState)
def set_offline(req: SwitchRequest, c: Ctx) -> OfflineState:
    """Offline mode on or off: LLM calls are served from the response cache only."""
    out = c.models.update(ModelSettingsUpdate(offline=req.enabled))
    return OfflineState(enabled=out.offline)


# ── review generation and connections ───────────────────────────────────────


@router.post("/reviews/generate", response_model=GenerateReviewsResult)
def generate_reviews(req: GenerateReviewsRequest, c: Ctx) -> GenerateReviewsResult:
    """Replay a strategy, review its trades (template stub or a model), queue them to rate."""
    import random

    from ilqs.api.reviews_gen import generate

    seed = req.seed if req.seed is not None else random.randrange(1_000_000)
    added, produced = generate(c, req.count, req.strategy, req.model, req.stub, seed)
    return GenerateReviewsResult(
        added=added, total=len(c.services.labels.queue()), produced_by=produced
    )


def _connections(c: AppContext) -> ConnectionsResponse:
    from ilqs.broker.credentials import status

    s = c.services.settings
    px = status(s)
    claude_bin = c.services.registry.claude_binary.find()
    return ConnectionsResponse(
        projectx=ProjectXStatus(
            configured=bool(px["configured"]),
            user=px["user"] if isinstance(px["user"], str) else None,
            account=px["account"] if isinstance(px["account"], str) else None,
            source=px["source"] if isinstance(px["source"], str) else None,
            execution_enabled=s.allow_execution,
            live_feed=c.services.components.get("market") != "SyntheticMarketFeed",
        ),
        claude=ClaudeStatus(installed=claude_bin is not None, binary=claude_bin),
    )


@router.get("/connections", response_model=ConnectionsResponse)
def connections(c: Ctx) -> ConnectionsResponse:
    """ProjectX and Claude connection status. Never returns a key."""
    return _connections(c)


@router.post("/connections/projectx/disconnect", response_model=ConnectionsResponse)
def projectx_disconnect(c: Ctx) -> ConnectionsResponse:
    """Forget the saved ProjectX user and delete its Keychain key."""
    from ilqs.broker.credentials import disconnect

    disconnect(c.services.settings)
    return _connections(c)


@router.get("/connections/projectx/accounts", response_model=ProjectXAccounts)
def projectx_accounts(c: Ctx) -> ProjectXAccounts:
    """The connected login's active accounts and which one the desk uses (read-only)."""
    from ilqs.broker import credentials

    s = c.services.settings
    try:
        rows = credentials.accounts(s)
    except Exception as e:  # login or network: report as a gateway error, never a crash
        raise IlqsError(ErrorCode.E_BROKER_DISCONNECTED, f"ProjectX: {e}"[:200]) from e
    cr = credentials.load(s)
    return ProjectXAccounts(
        items=[ProjectXAccount.model_validate(r) for r in rows],
        selected=cr.account if cr else None,
    )


@router.post("/connections/projectx/account", response_model=ConnectionsResponse)
def projectx_choose_account(req: ChooseAccountRequest, c: Ctx) -> ConnectionsResponse:
    """Save the account the desk trades. A backend restart applies it."""
    from ilqs.broker import credentials

    try:
        credentials.choose_account(c.services.settings, req.account)
    except ValueError as e:
        raise IlqsError(ErrorCode.E_CONFIG, str(e)) from e
    return _connections(c)
