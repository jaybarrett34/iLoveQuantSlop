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
  BracketOrder,
  CancelAllResponse,
  ChatProgress,
  ChatReply,
  ChatRequest,
  ChatSocketError,
  ConnectionsResponse,
  ProjectXAccounts,
  DeskState,
  DraftRequest,
  FlattenResponse,
  GenerateReviewsRequest,
  GenerateReviewsResult,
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
  SpeakResult,
  TranscribeResult,
  VoiceStatus,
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
  /** Approve a draft; pass the ticket when it was edited on the chart. */
  approve(clientId: string, ticket?: BracketOrder): Promise<ApproveResult> {
    const body = ticket ? { client_id: clientId, ticket } : { client_id: clientId };
    return this.http.post<ApproveResult>("/orders/approve", body);
  }
  /** Move a working order (chart drag); returns the new desk state. */
  modifyLine(orderId: string, price: number): Promise<DeskState> {
    return this.http.post<DeskState>("/orders/modify", { order_id: orderId, price });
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

  /**
   * One turn over WS /ws/chat: progress events (thinking, tool start/done) arrive while the
   * turn runs, then the reply. The reply text itself is not token-streamed (the Claude CLI
   * returns it whole); the chat panel reveals it progressively. Falls back to POST /chat
   * when the socket cannot open (older backends, the mock server).
   */
  chatStream(req: ChatRequest, onProgress: (p: ChatProgress) => void): Promise<ChatReply> {
    type Msg = ChatProgress | ChatSocketError | ({ type: "reply" } & ChatReply);
    return new Promise((resolve, reject) => {
      let opened = false;
      let settled = false;
      const ws = new WebSocket(this.http.wsUrl("/ws/chat"));
      const done = (fn: () => void) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        ws.close();
        fn();
      };
      const timer = setTimeout(
        () => done(() => reject(new Error("the assistant timed out"))),
        240_000,
      );
      ws.onopen = () => {
        opened = true;
        ws.send(JSON.stringify(req));
      };
      ws.onmessage = (ev) => {
        let m: Msg;
        try {
          m = JSON.parse(String(ev.data)) as Msg;
        } catch {
          return;
        }
        if (m.type === "progress") onProgress(m);
        else if (m.type === "error")
          done(() => reject(new Error(`${m.message} (${m.error_code})`)));
        else if (m.type === "reply") done(() => resolve(m));
      };
      ws.onclose = () => {
        if (settled) return;
        if (!opened) done(() => this.chat(req).then(resolve, reject));
        else done(() => reject(new Error("the connection closed mid-turn")));
      };
    });
  }

  // ── voice (Gemini STT/TTS on the server; keys never reach the app) ────────
  voiceStatus(): Promise<VoiceStatus> {
    return this.http.get<VoiceStatus>("/voice/status");
  }
  transcribe(audio_b64: string, mime: string): Promise<TranscribeResult> {
    return this.http.post<TranscribeResult>(
      "/voice/transcribe",
      { audio_b64, mime },
      { timeoutMs: 60_000 },
    );
  }
  speak(text: string, voice?: string): Promise<SpeakResult> {
    return this.http.post<SpeakResult>(
      "/voice/speak",
      { text, voice: voice ?? null },
      { timeoutMs: 60_000 },
    );
  }

  // ── connections ───────────────────────────────────────────────────────────
  connections(): Promise<ConnectionsResponse> {
    return this.http.get<ConnectionsResponse>("/connections");
  }
  projectXAccounts(): Promise<ProjectXAccounts> {
    return this.http.get<ProjectXAccounts>("/connections/projectx/accounts");
  }
  chooseProjectXAccount(account: string): Promise<ConnectionsResponse> {
    return this.http.post<ConnectionsResponse>("/connections/projectx/account", { account });
  }
  disconnectProjectX(): Promise<ConnectionsResponse> {
    return this.http.post<ConnectionsResponse>("/connections/projectx/disconnect");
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
  /** Replay a strategy and queue its trades' reviews (template stub or a model) to rate. */
  generateReviews(req: GenerateReviewsRequest): Promise<GenerateReviewsResult> {
    return this.http.post<GenerateReviewsResult>("/reviews/generate", req, { timeoutMs: 600_000 });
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
