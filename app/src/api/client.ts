/**
 * The one typed client for the ilqs backend (PRD section 4.8). Every HTTP and WebSocket
 * call the renderer makes goes through this class.
 *
 * Extension endpoints (not yet in the PRD list) resolve to null when the backend
 * answers 404 or 405, so the UI can say "not available" instead of failing.
 */

import { ApiError, HttpTransport } from "./http";
import { JsonSocket } from "./socket";
import type {
  AddModelRequest,
  BacktestEvent,
  BacktestRequest,
  BacktestStarted,
  BarsResponse,
  ChatRequest,
  ChatTurn,
  DeskState,
  DraftRequest,
  DraftResponse,
  Fill,
  Health,
  LabelCell,
  LabelExportResponse,
  LabelSaveResponse,
  LabelsResponse,
  MarketMessage,
  ModelInfo,
  NoteRef,
  ResultJson,
  ReviewToScore,
  Rubric,
  SaveStrategyResponse,
  StrategyDoc,
  StrategySummary,
} from "./types";

export const DEFAULT_BACKEND_URL = "http://127.0.0.1:8765";

/** null for "endpoint not there", rethrow anything else. */
async function optional<T>(p: Promise<T>): Promise<T | null> {
  try {
    return await p;
  } catch (err) {
    if (err instanceof ApiError && (err.status === 404 || err.status === 405)) return null;
    throw err;
  }
}

const enc = encodeURIComponent;

/** Result of a human approval, whichever envelope the backend used. */
export interface ApproveOutcome {
  accepted: boolean;
  message: string;
}

function obj(raw: unknown): Record<string, unknown> {
  return raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {};
}

/** Strategy list as summaries: accepts a bare summary list or {strategies: [{spec, yaml}]}. */
export function toSummaries(raw: unknown): StrategySummary[] {
  const list = Array.isArray(raw) ? raw : obj(raw).strategies;
  if (!Array.isArray(list)) return [];
  return list
    .map((item) => {
      const o = obj(item);
      const spec = obj(o.spec ?? o);
      return {
        name: String(spec.name ?? ""),
        description: String(spec.description ?? ""),
        version: Number(spec.version ?? 1),
        source: String(spec.source ?? "user"),
      };
    })
    .filter((s) => s.name);
}

/**
 * A label row as strings with canonical id columns, whichever store wrote it:
 * review_id (or trade_id / id) and question_id (or id); note ids as a ";" list.
 */
export function toLabelRow(raw: unknown): Record<string, string> {
  const o = obj(raw);
  const row: Record<string, string> = {};
  for (const [k, v] of Object.entries(o)) {
    row[k] = Array.isArray(v) ? v.join(";") : v == null ? "" : String(v);
  }
  const id = row.review_id || row.trade_id || row.id;
  if (id && ("setup_read" in row || "review_id" in row || "trade_id" in row)) row.review_id = id;
  if (row.question_id || "question" in row) row.question_id = row.question_id || row.id || "";
  if (!row.relevant_note_ids && row.relevant_notes) row.relevant_note_ids = row.relevant_notes;
  return row;
}

/** A queue item: either {review_id, review, trade} or a flat TradeReview with `trade`. */
export function toReviewToScore(raw: unknown): ReviewToScore {
  const o = obj(raw);
  if (o.review && typeof o.review === "object") return o as unknown as ReviewToScore;
  const review = o as unknown as ReviewToScore["review"];
  return {
    review_id: String(o.review_id ?? o.trade_id ?? ""),
    review,
    trade: obj(o.trade) as ReviewToScore["trade"],
    produced_by: typeof o.produced_by === "string" ? o.produced_by : "",
  };
}

/** {verdict, submitted} (PRD schema) or {accepted, message, ...}. */
export function toApproveOutcome(raw: unknown): ApproveOutcome {
  const o = obj(raw);
  if (typeof o.accepted === "boolean") {
    return { accepted: o.accepted, message: String(o.message ?? "") };
  }
  const sub = obj(o.submitted);
  const id = sub.broker_order_id ? `, order ${String(sub.broker_order_id)}` : "";
  return { accepted: Boolean(o.submitted), message: `Working at broker${id}` };
}

export class ApiClient {
  readonly http: HttpTransport;

  constructor(readonly baseUrl: string = DEFAULT_BACKEND_URL) {
    this.http = new HttpTransport(baseUrl.replace(/\/$/, ""));
  }

  // ── desk ──────────────────────────────────────────────────────────────────
  health(): Promise<Health> {
    return this.http.get<Health>("/health", undefined, { timeoutMs: 2500 });
  }
  state(): Promise<DeskState> {
    return this.http.get<DeskState>("/state");
  }
  bars(minutes = 390): Promise<BarsResponse> {
    return this.http.get<BarsResponse>("/bars", { minutes, limit: minutes, timeframe: "1m" });
  }
  marketSocket(): JsonSocket<MarketMessage> {
    return new JsonSocket<MarketMessage>(this.http.wsUrl("/ws/market"), { reconnect: true });
  }

  // ── orders ────────────────────────────────────────────────────────────────
  draftOrder(req: DraftRequest): Promise<DraftResponse> {
    return this.http.post<DraftResponse>("/orders/draft", req);
  }
  async approve(clientId: string): Promise<ApproveOutcome> {
    return toApproveOutcome(
      await this.http.post<unknown>("/orders/approve", { client_id: clientId }),
    );
  }
  async cancelAll(): Promise<{ cancelled: number | null }> {
    const r = obj(await this.http.post<unknown>("/orders/cancel_all"));
    return { cancelled: typeof r.cancelled === "number" ? r.cancelled : null };
  }
  async flatten(): Promise<{ fills: Fill[] }> {
    const r = obj(await this.http.post<unknown>("/orders/flatten"));
    return { fills: Array.isArray(r.fills) ? (r.fills as Fill[]) : [] };
  }
  /** POST /orders/auto_approve (PRD), falling back to /settings/auto_approve. Returns the new state. */
  async setAutoApprove(enabled: boolean): Promise<boolean> {
    const r =
      (await optional(this.http.post<unknown>("/orders/auto_approve", { enabled }))) ??
      (await this.http.post<unknown>("/settings/auto_approve", { enabled }));
    const o = obj(r);
    return Boolean(o.enabled ?? o.auto_approve);
  }

  // ── assistant ─────────────────────────────────────────────────────────────
  chat(req: ChatRequest): Promise<ChatTurn> {
    return this.http.post<ChatTurn>("/chat", req, { timeoutMs: 180_000 });
  }

  // ── backtests ─────────────────────────────────────────────────────────────
  startBacktest(req: BacktestRequest): Promise<BacktestStarted> {
    return this.http.post<BacktestStarted>("/backtest", req);
  }
  backtestSocket(runId: string): JsonSocket<BacktestEvent> {
    return new JsonSocket<BacktestEvent>(this.http.wsUrl(`/ws/backtest/${enc(runId)}`));
  }

  // ── strategies ────────────────────────────────────────────────────────────
  async strategies(): Promise<StrategySummary[]> {
    return toSummaries(await this.http.get<unknown>("/strategies"));
  }
  strategy(name: string): Promise<StrategyDoc> {
    return this.http.get<StrategyDoc>(`/strategies/${enc(name)}`);
  }
  /** Validate only (confirm=false) or validate and write strategies/<name>.yml. */
  async saveStrategy(yaml: string, confirm: boolean): Promise<SaveStrategyResponse> {
    const r = obj(await this.http.post<unknown>("/strategies", { yaml, confirm }));
    const spec = obj(r.spec) as unknown as SaveStrategyResponse["spec"];
    const name = String(spec?.name ?? r.name ?? "");
    const path = typeof r.path === "string" ? r.path : null;
    return {
      saved: Boolean(r.saved ?? r.ok ?? path),
      spec: { ...spec, name },
      yaml: typeof r.yaml === "string" ? r.yaml : yaml,
      path,
    };
  }

  // ── results ───────────────────────────────────────────────────────────────
  async resultNames(): Promise<string[]> {
    const r = obj(await this.http.get<unknown>("/results"));
    const list = r.names ?? r.results;
    return Array.isArray(list) ? list.map(String) : [];
  }
  result(name: string): Promise<ResultJson> {
    return this.http.get<ResultJson>(`/results/${enc(name)}`);
  }

  // ── labels ────────────────────────────────────────────────────────────────
  async labels(set: string): Promise<LabelsResponse> {
    const r = obj(await this.http.get<unknown>(`/labels/${enc(set)}`));
    const rows = Array.isArray(r.rows) ? r.rows.map(toLabelRow) : [];
    return { set, rows };
  }
  saveLabel(set: string, row: Record<string, LabelCell>): Promise<LabelSaveResponse> {
    return this.http.post<LabelSaveResponse>(`/labels/${enc(set)}`, { row });
  }
  /** Extension: the rubric text parsed per dimension. */
  rubric(): Promise<Rubric | null> {
    return optional(this.http.get<Rubric>("/rubric"));
  }
  /** Extension: labels/reviews_to_score.jsonl. */
  async reviewQueue(): Promise<ReviewToScore[] | null> {
    const r = await optional(this.http.get<unknown>("/reviews/queue"));
    if (r === null) return null;
    const items = obj(r).items;
    return Array.isArray(items) ? items.map(toReviewToScore) : [];
  }
  /** Extension: corpus/notes ids and titles. */
  async notes(): Promise<NoteRef[] | null> {
    const r = await optional(this.http.get<{ notes: NoteRef[] }>("/notes"));
    return r ? r.notes : null;
  }
  /** Extension: writes results/labels_summary.json. */
  exportLabels(): Promise<LabelExportResponse | null> {
    return optional(this.http.post<LabelExportResponse>("/export/labels"));
  }

  // ── settings ──────────────────────────────────────────────────────────────
  async models(): Promise<ModelInfo[]> {
    return (await this.http.get<{ models: ModelInfo[] }>("/settings/models")).models;
  }
  /**
   * Add an OpenAI-compatible model. Sends the PRD body; if the backend answers with the
   * whole settings object instead of the new model, it expects {add, active}, so resend.
   */
  async addModel(req: AddModelRequest): Promise<ModelInfo> {
    let r = obj(await this.http.post<unknown>("/settings/models", req));
    if (!r.name) {
      const add = { ...req, kind: "openai_compat" };
      r = obj(await this.http.post<unknown>("/settings/models", { add, active: req.name }));
      const list = Array.isArray(r.models) ? (r.models as ModelInfo[]) : [];
      const hit = list.find((m) => m.name === req.name);
      if (!hit) throw new Error("the backend did not register the model");
      return hit;
    }
    return r as unknown as ModelInfo;
  }
  /** Extension: cache-only mode for every provider. */
  setOffline(enabled: boolean): Promise<{ enabled: boolean } | null> {
    return optional(this.http.post<{ enabled: boolean }>("/settings/offline", { enabled }));
  }
}
