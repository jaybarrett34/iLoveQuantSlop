/**
 * Shared app context: the API client, live stores and the cross-view event bus.
 * Every view receives the same Ctx; nothing reaches for globals.
 */

import type { ApiClient } from "../api/client";
import type { JsonSocket } from "../api/socket";
import type {
  BacktestAction,
  Bar,
  ConfirmStrategyAction,
  DeskState,
  Fill,
  MarketMessage,
  Trade,
} from "../api/types";
import type { BackendStatus, IlqsBridge } from "../bridge";
import { Emitter, Store } from "../lib/store";

export type TabId = "desk" | "strategies" | "results" | "labels" | "journal";

export type ConnPhase = "connecting" | "up" | "down";

export interface ConnState {
  phase: ConnPhase;
  detail: string;
}

export interface JournalEntry {
  ts: string;
  kind: "order" | "fill" | "trade" | "backtest" | "strategy" | "system";
  text: string;
}

export type AppEvents = {
  backtest: BacktestAction;
  "confirm-strategy": ConfirmStrategyAction;
  tab: TabId;
  journal: JournalEntry;
  "strategies-changed": string | null;
  toast: { text: string; tone?: "info" | "error" };
  "live-bar": Bar;
};

export class Ctx {
  readonly desk = new Store<DeskState | null>(null);
  readonly conn = new Store<ConnState>({ phase: "connecting", detail: "" });
  readonly backend = new Store<BackendStatus | null>(null);
  readonly activeStrategy = new Store<string | null>(null);
  readonly model = new Store<string>("claude");
  /** The backend's active provider from /health ("fake" means scripted offline replies). */
  readonly provider = new Store<string | null>(null);
  readonly offline = new Store<boolean>(false);
  readonly bus = new Emitter<AppEvents>();

  constructor(
    readonly api: ApiClient,
    readonly bridge: IlqsBridge,
  ) {}

  journal(kind: JournalEntry["kind"], text: string, ts = new Date().toISOString()): void {
    this.bus.emit("journal", { ts, kind, text });
  }

  toast(text: string, tone: "info" | "error" = "info"): void {
    this.bus.emit("toast", { text, tone });
  }

  /** Re-read GET /state now (after any order action). */
  async refreshDesk(): Promise<void> {
    try {
      this.desk.set(await this.api.state());
    } catch {
      /* the health loop reports outages */
    }
  }

  /** Run once when the backend first answers /health. */
  whenUp(fn: () => void): void {
    let done = false;
    this.conn.subscribe((c) => {
      if (c.phase === "up" && !done) {
        done = true;
        fn();
      }
    });
  }
}

/**
 * Polls /health and /state and owns the market socket. Health drives the connection
 * dot and the "backend unreachable" banner; the socket feeds live bars.
 */
export class BackendLink {
  private socket: JsonSocket<MarketMessage> | null = null;
  private healthTimer: ReturnType<typeof setTimeout> | null = null;
  private stateTimer: ReturnType<typeof setInterval> | null = null;

  constructor(private readonly ctx: Ctx) {}

  start(): void {
    void this.checkHealth();
    this.stateTimer = setInterval(() => {
      if (this.ctx.conn.get().phase === "up") void this.ctx.refreshDesk();
    }, 2000);
    this.ctx.bridge.onBackendStatus((s) => this.ctx.backend.set(s));
    void this.ctx.bridge.backendStatus().then((s) => this.ctx.backend.set(s));
  }

  stop(): void {
    if (this.healthTimer) clearTimeout(this.healthTimer);
    if (this.stateTimer) clearInterval(this.stateTimer);
    this.socket?.close();
  }

  private async checkHealth(): Promise<void> {
    const prev = this.ctx.conn.get();
    try {
      const h = await this.ctx.api.health();
      if (this.ctx.provider.get() !== h.provider) this.ctx.provider.set(h.provider);
      if (prev.phase !== "up") {
        const detail = Object.entries(h.components ?? {})
          .map(([k, v]) => `${k}: ${v}`)
          .join(", ");
        this.ctx.conn.set({ phase: "up", detail });
        this.openSocket();
        void this.ctx.refreshDesk();
      }
    } catch (err) {
      if (prev.phase !== "down") {
        this.ctx.conn.set({ phase: "down", detail: (err as Error).message });
      }
    }
    const next = this.ctx.conn.get().phase === "up" ? 4000 : 1000;
    this.healthTimer = setTimeout(() => void this.checkHealth(), next);
  }

  private openSocket(): void {
    if (this.socket) return;
    const s = this.ctx.api.marketSocket();
    s.onMessage((m) => {
      if (m.type === "bar") this.ctx.bus.emit("live-bar", m.bar);
      else if (m.type === "state") this.ctx.desk.set(m.state);
      else if (m.type === "fill") this.ctx.journal("fill", fillText(m.fill), m.fill.ts);
    });
    this.socket = s.open();
  }
}

export function fillText(f: Fill): string {
  return `${f.side === "buy" ? "Bought" : "Sold"} ${f.qty} @ ${f.price.toFixed(2)} (${f.reason.replace("_", " ")})`;
}

export function tradeText(t: Trade): string {
  const sign = t.pnl_usd >= 0 ? "+" : "-";
  return `${t.side === "buy" ? "Long" : "Short"} ${t.qty} closed by ${t.exit_reason.replace("_", " ")}: ${sign}$${Math.abs(t.pnl_usd).toFixed(2)}`;
}
