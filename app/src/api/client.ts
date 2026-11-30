/**
 * The one typed client for the ilqs backend (PRD section 4.8). Every HTTP and WebSocket
 * call the renderer makes goes through this class, with the request and response types
 * of the wire contract (src/api/types.ts, generated from src/ilqs/api/schemas.py).
 */

import { HttpTransport } from "./http";
import { JsonSocket } from "./socket";
import type {
  ApproveResult,
  BacktestRequest,
  BacktestStarted,
  BacktestStep,
  BarsResponse,
  CancelAllResponse,
  ChatReply,
  ChatRequest,
  DeskState,
  DraftRequest,
  FlattenResponse,
  HealthResponse,
  LabelCell,
  LabelExportResult,
  LabelRows,
  LabelSaveResult,
  MarketMessage,
  ModelEntry,
  ModelSettings,
  NewModel,
  NotesResponse,
  NoteRef,
  OfflineState,
  ResultJson,
  ResultsList,
  ReviewQueue,
  ReviewToScore,
  RubricResponse,
  SaveStrategyResponse,
  StrategyDoc,
  StrategyList,
  StrategySpec,
  TicketView,
} from "./types";

export const DEFAULT_BACKEND_URL = "http://127.0.0.1:8765";

const enc = encodeURIComponent;

export class ApiClient {
  readonly http: HttpTransport;

  constructor(readonly baseUrl: string = DEFAULT_BACKEND_URL) {
    this.http = new HttpTransport(baseUrl.replace(/\/$/, ""));
  }

  // ── desk ──────────────────────────────────────────────────────────────────
  health(): Promise<HealthResponse> {
    return this.http.get<HealthResponse>("/health", undefined, { timeoutMs: 2500 });
  }
  state(): Promise<DeskState> {
    return this.http.get<DeskState>("/state");
  }
  bars(minutes = 390): Promise<BarsResponse> {
    return this.http.get<BarsResponse>("/bars", { limit: minutes, timeframe: "1m" });
  }
  marketSocket(): JsonSocket<MarketMessage> {
    return new JsonSocket<MarketMessage>(this.http.wsUrl("/ws/market"), { reconnect: true });
  }

  // ── orders ────────────────────────────────────────────────────────────────
  draftOrder(req: DraftRequest): Promise<TicketView> {
    return this.http.post<TicketView>("/orders/draft", req);
  }
  approve(clientId: string): Promise<ApproveResult> {
    return this.http.post<ApproveResult>("/orders/approve", { client_id: clientId });
  }
  cancelAll(): Promise<CancelAllResponse> {
    return this.http.post<CancelAllResponse>("/orders/cancel_all");
  }
  flatten(): Promise<FlattenResponse> {
    return this.http.post<FlattenResponse>("/orders/flatten");
  }
  /** Turn auto-approve on or off; returns the new desk state. */
  setAutoApprove(enabled: boolean): Promise<DeskState> {
    return this.http.post<DeskState>("/settings/auto_approve", { enabled });
  }

  // ── assistant ─────────────────────────────────────────────────────────────
  chat(req: ChatRequest): Promise<ChatReply> {
    return this.http.post<ChatReply>("/chat", req, { timeoutMs: 180_000 });
  }

  // ── backtests ─────────────────────────────────────────────────────────────
  startBacktest(req: BacktestRequest): Promise<BacktestStarted> {
    return this.http.post<BacktestStarted>("/backtest", req);
  }
  backtestSocket(runId: string): JsonSocket<BacktestStep> {
    return new JsonSocket<BacktestStep>(this.http.wsUrl(`/ws/backtest/${enc(runId)}`));
  }

  // ── strategies ────────────────────────────────────────────────────────────
  async strategies(): Promise<StrategySpec[]> {
    return (await this.http.get<StrategyList>("/strategies")).strategies.map((d) => d.spec);
  }
  strategy(name: string): Promise<StrategyDoc> {
    return this.http.get<StrategyDoc>(`/strategies/${enc(name)}`);
  }
  /** The human's Confirm: validate the YAML and write strategies/<name>.yml. */
  saveStrategy(yaml: string): Promise<SaveStrategyResponse> {
    return this.http.post<SaveStrategyResponse>("/strategies", { yaml });
  }

  // ── results ───────────────────────────────────────────────────────────────
  async resultNames(): Promise<string[]> {
    return (await this.http.get<ResultsList>("/results")).results;
  }
  result(name: string): Promise<ResultJson> {
    return this.http.get<ResultJson>(`/results/${enc(name)}`);
  }

  // ── labels ────────────────────────────────────────────────────────────────
  labels(set: string): Promise<LabelRows> {
    return this.http.get<LabelRows>(`/labels/${enc(set)}`);
  }
  saveLabel(set: string, row: Record<string, LabelCell>): Promise<LabelSaveResult> {
    return this.http.post<LabelSaveResult>(`/labels/${enc(set)}`, { row });
  }
  rubric(): Promise<RubricResponse> {
    return this.http.get<RubricResponse>("/rubric");
  }
  /** labels/reviews_to_score.jsonl, in queue order. */
  async reviewQueue(): Promise<ReviewToScore[]> {
    return (await this.http.get<ReviewQueue>("/reviews/queue")).items;
  }
  /** corpus/notes ids and titles. */
  async notes(): Promise<NoteRef[]> {
    return (await this.http.get<NotesResponse>("/notes")).notes;
  }
  /** Writes results/labels_summary.json. */
  exportLabels(): Promise<LabelExportResult> {
    return this.http.post<LabelExportResult>("/export/labels");
  }

  // ── settings ──────────────────────────────────────────────────────────────
  async models(): Promise<ModelEntry[]> {
    return (await this.http.get<ModelSettings>("/settings/models")).models;
  }
  /** Register an OpenAI-compatible model and make it the active one. */
  async addModel(m: NewModel): Promise<ModelEntry> {
    const res = await this.http.post<ModelSettings>("/settings/models", {
      add: m,
      active: m.name,
    });
    const hit = res.models.find((x) => x.name === m.name);
    if (!hit) throw new Error("the backend did not register the model");
    return hit;
  }
  /** Cache-only mode for every provider. */
  setOffline(enabled: boolean): Promise<OfflineState> {
    return this.http.post<OfflineState>("/settings/offline", { enabled });
  }
}
