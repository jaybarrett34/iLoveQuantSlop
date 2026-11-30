/**
 * Wire contracts between the app and the ilqs backend.
 *
 * Shapes mirror src/ilqs/core/models.py and src/ilqs/api/schemas.py (Pydantic, JSON
 * mode: datetimes are ISO 8601 strings, enums are their string values). The few
 * endpoints the PRD does not name yet (rubric, review queue, notes, label export,
 * offline switch) are marked "extension" and degrade gracefully when absent.
 */

export type IsoTime = string;

// ── market data ─────────────────────────────────────────────────────────────

export interface Bar {
  ts: IsoTime;
  o: number;
  h: number;
  l: number;
  c: number;
  v?: number;
}

export interface BarsResponse {
  source: string;
  bars: Bar[];
}

export type MarketMessage =
  | { type: "snapshot"; bars: Bar[] }
  | { type: "bar"; bar: Bar }
  | { type: "state"; state: DeskState }
  | { type: "fill"; fill: Fill }
  | { type: "end" };

// ── LLM analysis ────────────────────────────────────────────────────────────

export type Direction = "up" | "down" | "flat";

export interface MarketCall {
  direction: Direction;
  confidence: number;
  horizon_minutes: number;
  rationale: string;
  key_levels?: number[];
  cited_sources?: string[];
}

// ── orders, fills, trades ───────────────────────────────────────────────────

export type Side = "buy" | "sell";
export type OrderType = "market" | "limit" | "stop";
export type OrderSource = "human" | "ai_approved" | "ai_auto" | "strategy";
export type FillReason = "entry" | "take_profit" | "stop_loss" | "flatten" | "session_end";

export interface BracketOrder {
  client_id: string;
  side: Side;
  qty: number;
  type?: OrderType;
  price: number | null;
  stop_loss: number;
  take_profit: number;
  source?: OrderSource;
  note?: string;
}

export interface Fill {
  client_id: string;
  ts: IsoTime;
  side: Side;
  qty: number;
  price: number;
  reason: FillReason;
}

export interface Trade {
  client_id: string;
  side: Side;
  qty: number;
  entry_ts: IsoTime;
  entry_price: number;
  exit_ts: IsoTime;
  exit_price: number;
  exit_reason: FillReason;
  pnl_ticks: number;
  pnl_usd: number;
  source?: OrderSource;
}

// ── guardrail and desk state ────────────────────────────────────────────────

export interface CheckResult {
  name: string;
  passed: boolean;
  reason: string;
}

export interface GuardrailVerdict {
  passed: boolean;
  checks: CheckResult[];
}

export interface AutoApproveDecision {
  approve: boolean;
  reasons?: string[];
  [k: string]: unknown;
}

export type AccountKind = "practice" | "combine" | "xfa" | "live_funded";

export interface AccountInfo {
  account_id: string;
  name: string;
  kind: AccountKind;
  balance: number;
  can_trade: boolean;
}

export interface DeskState {
  last_price: number | null;
  position_qty: number;
  position_avg: number | null;
  working: BracketOrder[];
  day_pnl_usd: number;
  auto_approve: boolean;
  auto_approved_today: number;
  account: AccountInfo | null;
}

export interface SubmitResponse {
  client_id: string;
  broker_order_id: string;
  duplicate: boolean;
  source: OrderSource;
}

export interface DraftRequest {
  side: Side;
  qty?: number;
  price: number;
  stop_loss: number;
  take_profit: number;
  note?: string;
  calibrated_confidence?: number | null;
  source?: OrderSource;
  client_id?: string;
}

export interface DraftResponse {
  ticket: BracketOrder;
  verdict: GuardrailVerdict;
  auto: AutoApproveDecision;
  submitted: SubmitResponse | null;
}

export interface ApproveResponse {
  verdict: GuardrailVerdict;
  submitted: SubmitResponse;
}

export interface AutoApproveStatus {
  enabled: boolean;
  min_confidence: number;
  max_per_day: number;
  approved_today: number;
}

// ── strategies ──────────────────────────────────────────────────────────────

export interface EntryRule {
  when: string;
  side?: Side;
  order?: OrderType;
  price?: string;
}

export interface ExitRule {
  stop_atr_mult?: number | null;
  stop_ticks?: number | null;
  stop_clamp_ticks?: [number, number] | null;
  target_r?: number;
  flat_by_ct?: string;
}

export interface MarketConditions {
  regime?: "trend" | "range" | "any";
  volatility?: "low" | "mid" | "high" | "any";
  session?: "rth" | "globex" | "any";
  notes?: string;
}

export interface StrategySpec {
  name: string;
  version?: number;
  description: string;
  instrument?: string;
  bar_minutes?: number;
  filters?: string[];
  entry: EntryRule;
  exit?: ExitRule;
  qty?: number;
  max_trades_per_day?: number;
  conditions?: MarketConditions;
  source?: "seed" | "user" | "assistant";
}

export interface StrategySummary {
  name: string;
  description: string;
  version: number;
  source: string;
}

/** GET /strategies/{name}: the parsed spec plus its YAML text. */
export interface StrategyDoc {
  spec: StrategySpec;
  yaml: string;
}

export interface SaveStrategyResponse {
  saved: boolean;
  spec: StrategySpec;
  yaml: string;
  path: string | null;
}

// ── backtests ───────────────────────────────────────────────────────────────

export type BacktestMode = "prior_data" | "monte_carlo";

export interface BacktestStats {
  trades: number;
  wins: number;
  win_rate: number;
  net_usd: number;
  avg_usd: number;
  profit_factor: number | null;
  max_drawdown_usd: number;
  null_p_value?: number | null;
}

export interface MonteCarloSummary {
  runs: number;
  seed: number;
  generator: "random_walk" | "block_bootstrap";
  trades: number;
  win_rate: number;
  avg_usd: number;
  p5_run_usd: number;
  p50_run_usd: number;
  p95_run_usd: number;
  shown_run?: { stats?: BacktestStats; trades?: Trade[]; strategy?: string };
}

export interface BacktestStartPayload {
  mode: BacktestMode;
  strategy: string;
  bars_total: number;
  seed?: number | null;
  date?: string | null;
}

interface EventBase {
  run_id: string;
  seq: number;
}

export type BacktestEvent =
  | (EventBase & { kind: "start"; payload: BacktestStartPayload })
  | (EventBase & { kind: "bar"; payload: Bar })
  | (EventBase & { kind: "order_placed"; payload: BracketOrder })
  | (EventBase & { kind: "fill"; payload: Fill })
  | (EventBase & { kind: "trade_closed"; payload: Trade })
  | (EventBase & { kind: "summary"; payload: BacktestStats | MonteCarloSummary })
  | (EventBase & { kind: "error"; payload: { error_code: string; message: string } });

export interface BacktestRequest {
  strategy: string;
  mode?: BacktestMode;
  date?: string;
  seed?: number;
  runs?: number;
  speed?: number;
}

export interface BacktestStarted {
  run_id: string;
  mode: BacktestMode;
  strategy: string;
  ws_path: string;
}

// ── chat ────────────────────────────────────────────────────────────────────

export type ChatRole = "user" | "assistant" | "tool" | "system";

export interface ChatMessage {
  role: ChatRole;
  content: string;
}

export interface ToolCall {
  name: string;
  args?: Record<string, unknown>;
  ok?: boolean;
}

export interface SignalAction {
  type: "signal";
  call: MarketCall;
  calibrated_confidence?: number | null;
  checks?: CheckResult[];
}

/** A drafted ticket: the backend's DraftResponse with a type tag. */
export interface TicketAction extends DraftResponse {
  type: "ticket";
}

export interface BacktestAction {
  type: "backtest";
  mode: BacktestMode;
  run_id: string;
  strategy?: string;
  date?: string;
}

export interface ConfirmStrategyAction {
  type: "confirm_strategy";
  spec: StrategySpec;
  yaml?: string;
}

export type UiAction = SignalAction | TicketAction | BacktestAction | ConfirmStrategyAction;

export interface ChatRequest {
  text: string;
  model?: string | null;
  history: ChatMessage[];
}

export interface ChatTurn {
  messages: ChatMessage[];
  tool_calls: ToolCall[];
  ui_actions: UiAction[];
}

// ── models and settings ─────────────────────────────────────────────────────

export interface ModelInfo {
  name: string;
  provider: string;
  model: string;
  base_url?: string | null;
  available: boolean;
  builtin: boolean;
}

export interface AddModelRequest {
  name: string;
  base_url: string;
  model: string;
}

// ── results ─────────────────────────────────────────────────────────────────

/** Any results/<name>.json. ExperimentResults adds `headline`; others are free-form. */
export type ResultJson = Record<string, unknown>;

export interface HeadlineTest {
  test: string;
  null_hypothesis: string;
  n: number;
  p_value: number | null;
  p_holm: number | null;
  reject: boolean | null;
  interpretation: string;
}

// ── labels ──────────────────────────────────────────────────────────────────

export interface ReviewScores {
  setup_read: number;
  execution: number;
  rule_adherence: number;
  lesson_quality: number;
  overall: number;
}

export type ScoreKey = keyof ReviewScores;

export interface TradeReview {
  trade_id: string;
  setup: string;
  execution: string;
  mistakes: string;
  rule_violations?: string[];
  lesson: string;
  self_scores?: ReviewScores | null;
}

/** One line of labels/reviews_to_score.jsonl. */
export interface ReviewToScore {
  review_id: string;
  review: TradeReview;
  trade: Record<string, string | number | null>;
  produced_by?: string;
}

/** Extension: GET /rubric. One entry per ReviewScores field. */
export interface RubricDimension {
  key: ScoreKey;
  title: string;
  question: string;
  anchors: Record<string, string>;
}

export interface Rubric {
  dimensions: RubricDimension[];
}

export interface NoteRef {
  id: string;
  title: string;
}

export interface LabelsResponse {
  set: string;
  rows: Record<string, string>[];
}

export type LabelCell = string | number | boolean | null;

export interface LabelSaveResponse {
  set: string;
  id: string;
  rows: number;
}

export interface LabelExportResponse {
  path: string;
}

// ── health ──────────────────────────────────────────────────────────────────

export interface Health {
  status: "ok";
  version: string;
  components: Record<string, string>;
  execution_enabled: boolean;
  live_broker: boolean;
}
