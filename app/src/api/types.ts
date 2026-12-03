/**
 * Wire contracts between the app and the ilqs backend.
 *
 * The source of truth is src/ilqs/api/schemas.py (with the core models it reuses).
 * Every interface here has exactly the fields of the Pydantic model of the same name
 * (JSON mode: datetimes are ISO 8601 strings, enums are their string values).
 * contract.json is generated from the Python side (`python -m ilqs.api.contract`) and
 * scripts/check-contract.mjs fails `npm test` when an interface here drifts from it.
 * App-only view types do not belong in this file.
 */

export type IsoTime = string;

// ── enums ───────────────────────────────────────────────────────────────────

export type Side = "buy" | "sell";
export type OrderType = "market" | "limit" | "stop";
export type OrderSource = "human" | "ai_approved" | "ai_auto" | "strategy";
export type FillReason = "entry" | "take_profit" | "stop_loss" | "flatten" | "session_end";
export type Direction = "up" | "down" | "flat";
export type AccountKind = "practice" | "combine" | "xfa" | "live_funded";
export type BacktestMode = "prior_data" | "monte_carlo";
export type ChatRole = "user" | "assistant" | "tool" | "system";
export type ModelKind = "claude" | "gemini" | "openai_compat" | "ollama";

// ── errors and health ───────────────────────────────────────────────────────

export interface ErrorBody {
  error_code: string;
  message: string;
  context?: Record<string, unknown>;
}

export interface HealthResponse {
  status: "ok";
  version: string;
  provider: string;
  broker: string;
  offline: boolean;
  execution_enabled: boolean;
  live_broker: boolean;
  components: Record<string, string>;
}

export interface OkResponse {
  ok: boolean;
}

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
  timeframe: string;
  bars: Bar[];
}

export interface StateMessage {
  type: "state";
  state: DeskState;
}

export interface BarMessage {
  type: "bar";
  bar: Bar;
}

/** The forming (not yet closed) 1-minute bar; revises the last candle. */
export interface TickMessage {
  type: "tick";
  bar: Bar;
}

export interface FillMessage {
  type: "fill";
  fill: Fill;
}

/** WS /ws/market: the desk state first, then bars, fills and new states. */
export type MarketMessage = StateMessage | BarMessage | TickMessage | FillMessage;

// ── orders, fills, trades ───────────────────────────────────────────────────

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
  reasons: string[];
}

export interface AccountInfo {
  account_id: string;
  name: string;
  kind: AccountKind;
  balance: number;
  can_trade: boolean;
}

/** One working price level at the broker; empty ``order_id`` means it cannot be moved yet. */
export interface OrderLine {
  order_id: string;
  kind: "entry" | "stop" | "target";
  side: Side;
  qty: number;
  price: number;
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
  lines?: OrderLine[];
  unrealized_pnl_usd?: number;
  realized_pnl_usd?: number;
  fees_usd?: number;
  trades_today?: number;
}

export interface ModifyRequest {
  order_id: string;
  price: number;
}

export interface CancelAllResponse extends DeskState {
  cancelled: number;
}

export interface FlattenResponse extends DeskState {
  fills: Fill[];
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
  /** Stated confidence; the server calibrates it. */
  confidence?: number | null;
  source?: OrderSource;
  client_id?: string | null;
}

/** POST /orders/draft, and the `ticket` ui_action. */
export interface TicketView {
  type: "ticket";
  ticket: BracketOrder;
  verdict: GuardrailVerdict;
  auto: AutoApproveDecision;
  risk_usd: number;
  reward_usd: number;
  calibrated_confidence: number | null;
  /** "isotonic" when a fitted calibrator produced the value, "identity" when it is the stated number. */
  calibration: "isotonic" | "identity";
  submitted: SubmitResponse | null;
}

export interface ApproveRequest {
  client_id: string;
  ticket?: BracketOrder | null;
}

export interface ApproveResult {
  accepted: boolean;
  message: string;
  verdict: GuardrailVerdict | null;
  submitted: SubmitResponse | null;
  error_code: string | null;
  state: DeskState;
}

export interface RejectRequest {
  client_id: string;
}

export interface SwitchRequest {
  enabled: boolean;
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

/** GET /strategies/{name}: the parsed spec plus its YAML text. */
export interface StrategyDoc {
  spec: StrategySpec;
  yaml: string;
}

export interface StrategyList {
  strategies: StrategyDoc[];
}

export interface SaveStrategyRequest {
  spec?: StrategySpec | null;
  yaml?: string | null;
}

export interface SaveStrategyResponse {
  ok: boolean;
  name: string;
  path: string;
  spec: StrategySpec;
  yaml: string;
}

// ── backtests ───────────────────────────────────────────────────────────────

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

export interface BacktestResult {
  strategy: string;
  mode: BacktestMode;
  seed: number | null;
  bars: number;
  trades: Trade[];
  equity: number[];
  stats: BacktestStats;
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
  shown_run: BacktestResult;
}

export interface BacktestStartPayload {
  mode: BacktestMode;
  strategy: string;
  bars_total: number;
  warmup_bars: number;
  seed: number;
  date?: string | null;
  simulated_fills: boolean;
}

export interface BacktestErrorPayload {
  error_code: string;
  message: string;
}

export type BacktestEventKind =
  "start" | "bar" | "order_placed" | "fill" | "trade_closed" | "summary" | "error";

/** One message of WS /ws/backtest/{run_id}; `payload` depends on `kind` (see BacktestStep). */
export interface BacktestEvent {
  run_id: string;
  seq: number;
  kind: BacktestEventKind;
  payload: Record<string, unknown>;
}

type Step<K extends BacktestEventKind, P> = Omit<BacktestEvent, "kind" | "payload"> & {
  kind: K;
  payload: P;
};

/** A BacktestEvent with its payload typed by kind. */
export type BacktestStep =
  | Step<"start", BacktestStartPayload>
  | Step<"bar", Bar>
  | Step<"order_placed", BracketOrder & { placed_at?: IsoTime }>
  | Step<"fill", Fill>
  | Step<"trade_closed", Trade>
  | Step<"summary", BacktestStats | MonteCarloSummary>
  | Step<"error", BacktestErrorPayload>;

export interface BacktestRequest {
  strategy: string;
  mode?: BacktestMode;
  date?: string | null;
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

export interface ChatMessage {
  role: ChatRole;
  content: string;
}

export interface ChartContext {
  timeframe?: "1m" | "5m";
  emas?: number[];
}

export type ChatScope = "desk" | "voice" | "strategies" | "results" | "journal";

export interface ChatRequest {
  text: string;
  model?: string | null;
  history?: ChatMessage[];
  strategy?: string | null;
  view?: "live" | "backtest" | null;
  scope?: ChatScope;
  chart?: ChartContext | null;
}

export interface ToolCallRecord {
  id: string;
  name: string;
  args?: Record<string, unknown>;
  ok: boolean;
  output?: unknown;
  error_code?: string | null;
  error?: string | null;
  external?: boolean;
  rerouted_from?: string | null;
}

export interface MarketCall {
  direction: Direction;
  confidence: number;
  horizon_minutes: number;
  rationale: string;
  key_levels?: number[];
  cited_sources?: string[];
}

export interface SignalAction {
  type: "signal";
  call: MarketCall;
  calibrated_confidence?: number | null;
  checks?: CheckResult[];
}

export interface BacktestAction {
  type: "backtest";
  mode: BacktestMode;
  run_id: string;
  strategy?: string | null;
  date?: string | null;
  seed?: number | null;
  runs?: number | null;
  tool?: string | null;
}

export interface ConfirmStrategyAction {
  type: "confirm_strategy";
  spec: StrategySpec;
  yaml: string;
}

export interface ErrorAction {
  type: "error";
  error_code: string;
  message: string;
}

export type UiAction =
  TicketView | BacktestAction | ConfirmStrategyAction | SignalAction | ErrorAction;

export interface ChatReply {
  messages: ChatMessage[];
  tool_calls: ToolCallRecord[];
  ui_actions: UiAction[];
  flags: string[];
}

export interface ChatSocketError {
  type: "error";
  error_code: string;
  message: string;
}

/** Per-step progress on /ws/chat before the reply. The reply text itself arrives whole. */
export interface ChatProgress {
  type: "progress";
  stage: "thinking" | "tool_start" | "tool_done";
  name: string | null;
  ok: boolean | null;
  step: number;
}

// ── models and settings ─────────────────────────────────────────────────────

export interface ModelEntry {
  name: string;
  kind: ModelKind;
  model: string;
  base_url: string | null;
  available: boolean;
  builtin: boolean;
  detail: string;
}

export interface ModelSettings {
  models: ModelEntry[];
  active: string;
  offline: boolean;
}

export interface NewModel {
  name: string;
  kind?: "openai_compat" | "ollama";
  base_url: string;
  model: string;
}

export interface ModelSettingsUpdate {
  add?: NewModel | null;
  active?: string | null;
  offline?: boolean | null;
}

export interface OfflineState {
  enabled: boolean;
}

// ── results ─────────────────────────────────────────────────────────────────

export interface ResultsList {
  results: string[];
}

/** GET /results/{name}: a results/<name>.json document as the eval runner wrote it. */
export type ResultJson = Record<string, unknown>;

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

export interface ReviewQueue {
  items: ReviewToScore[];
}

export interface GenerateReviewsRequest {
  count?: number;
  strategy?: string;
  model?: string | null;
  stub?: boolean;
  seed?: number | null;
}

export interface GenerateReviewsResult {
  added: number;
  total: number;
  produced_by: string;
}

// ── connections ─────────────────────────────────────────────────────────────

export interface ProjectXStatus {
  configured: boolean;
  user: string | null;
  account: string | null;
  source: string | null;
  execution_enabled: boolean;
  live_feed: boolean;
}

export interface ClaudeStatus {
  installed: boolean;
  binary: string | null;
}

export interface ConnectionsResponse {
  projectx: ProjectXStatus;
  claude: ClaudeStatus;
}

export interface ProjectXAccount {
  id: string;
  name: string;
  balance: number;
  can_trade: boolean;
  simulated: boolean;
}

export interface ProjectXAccounts {
  items: ProjectXAccount[];
  selected?: string | null;
}

export interface ChooseAccountRequest {
  account: string;
}

export interface RubricDimension {
  key: ScoreKey;
  title: string;
  fields: string[];
  question: string;
  anchors: Record<string, string>;
}

export interface RubricResponse {
  dimensions: RubricDimension[];
}

export interface NoteRef {
  id: string;
  title: string;
}

export interface NotesResponse {
  notes: NoteRef[];
}

export interface LabelSets {
  sets: string[];
}

/** GET /labels/{set}: CSV rows sorted by id, every cell as text, plus an `id` key. */
export interface LabelRows {
  set: string;
  rows: Record<string, string>[];
}

export type LabelCell = string | number | boolean | null;

export interface LabelSaveRequest {
  row: Record<string, LabelCell>;
}

export interface LabelSaveResult {
  ok: boolean;
  rows: number;
  path: string;
}

export interface LabelExportResult {
  ok: boolean;
  path: string;
}

// ── voice ───────────────────────────────────────────────────────────────────

export interface VoiceStatus {
  available: boolean;
  keys: number;
  healthy: number;
  stt_model: string;
  tts_model: string;
}

export interface TranscribeRequest {
  audio_b64: string;
  mime?: string;
}

export interface TranscribeResult {
  text: string;
}

export interface SpeakRequest {
  text: string;
  voice?: string | null;
}

export interface SpeakResult {
  pcm_b64: string;
  sample_rate: number;
}
