/**
 * Plays a backtest stream (WS /ws/backtest/{run_id}) onto the backtest chart.
 *
 * The backend paces the stream (about 10 seconds per run); the player only draws:
 * bars appear as they arrive, entries and exits are marked, and each trade gets a
 * green box (entry to target) and a red box (entry to stop) from entry bar to exit bar.
 */

import type { Ctx } from "../app/context";
import type { JsonSocket } from "../api/socket";
import type {
  BacktestAction,
  BacktestMode,
  BacktestStartPayload,
  BacktestStats,
  BacktestStep,
  BracketOrder,
  Fill,
  MonteCarloSummary,
  Trade,
} from "../api/types";
import type { UTCTimestamp } from "lightweight-charts";
import type { TradeZone } from "../chart/zones";
import { epochSec, plural } from "../lib/format";
import { cssVar } from "../lib/theme";
import { ChartPanel } from "./ChartPanel";

/** Where the player reports what happened (the chat panel implements this). */
export interface BacktestSink {
  onStart(info: BacktestStartPayload, runId: string): void;
  onFill(fill: Fill): void;
  onSummary(mode: BacktestMode, summary: BacktestStats | MonteCarloSummary, trades: Trade[]): void;
  onError(message: string): void;
}

export class BacktestPlayer {
  private socket: JsonSocket<BacktestStep> | null = null;
  private barTimes: number[] = [];
  private orders = new Map<string, BracketOrder>();
  private zones = new Map<string, TradeZone>();
  private trades: Trade[] = [];
  private info: BacktestStartPayload | null = null;
  private firstOpen = 0;
  private done = false;
  private runId = "";

  constructor(
    private readonly ctx: Ctx,
    private readonly panel: ChartPanel,
    private readonly sink: BacktestSink,
  ) {}

  get running(): boolean {
    return this.socket !== null && !this.done;
  }

  play(action: BacktestAction): void {
    this.stop();
    this.reset(action.mode, action.run_id);
    this.panel.setMode("backtest");
    const label = action.mode === "monte_carlo" ? "Monte Carlo" : "Replay";
    this.panel.status.textContent = `${label} connecting`;
    this.panel.status.dataset.state = "running";
    const s = this.ctx.api.backtestSocket(action.run_id);
    s.onMessage((ev) => this.onEvent(ev));
    s.onStatus((st) => {
      if (st === "closed" && !this.done && this.socket === s) {
        this.fail("Backtest stream closed before the summary arrived.");
      }
    });
    this.socket = s.open();
  }

  stop(): void {
    const s = this.socket;
    this.socket = null;
    s?.close();
  }

  private reset(mode: BacktestMode, runId: string): void {
    this.runId = runId;
    this.barTimes = [];
    this.orders.clear();
    this.zones.clear();
    this.trades = [];
    this.done = false;
    this.firstOpen = 0;
    this.info = {
      mode,
      strategy: "",
      bars_total: 0,
      warmup_bars: 0,
      seed: 0,
      date: null,
      simulated_fills: true,
    };
    this.panel.backtest.reset();
    this.panel.zonesLegend.textContent = "0";
  }

  private onEvent(ev: BacktestStep): void {
    if (ev.run_id && ev.run_id !== this.runId) return;
    switch (ev.kind) {
      case "start":
        this.info = ev.payload;
        this.sink.onStart(ev.payload, ev.run_id);
        this.panel.setBacktestInfo(this.subtitle(), this.statsLine());
        break;
      case "bar": {
        const t = epochSec(ev.payload.ts);
        if (!this.barTimes.length) this.firstOpen = ev.payload.o;
        if (this.barTimes.at(-1) !== t) this.barTimes.push(t);
        this.panel.backtest.pushBar(ev.payload);
        // Keep the whole session in view while it draws (cheap: every 10 bars).
        if (this.barTimes.length % 10 === 1) this.panel.backtest.fit();
        this.panel.setBacktestLast(ev.payload.c, this.firstOpen);
        this.progress();
        break;
      }
      case "order_placed":
        this.orders.set(ev.payload.client_id, ev.payload);
        break;
      case "fill":
        this.onFill(ev.payload);
        break;
      case "trade_closed":
        this.trades.push(ev.payload);
        this.progress();
        break;
      case "summary":
        this.finish(ev.payload);
        break;
      case "error":
        this.fail(`${ev.payload.error_code}: ${ev.payload.message}`);
        break;
    }
  }

  /** The bar a second-stamped fill belongs to: the latest bar opened at or before it. */
  private barTimeFor(iso: string): UTCTimestamp {
    const t = epochSec(iso);
    let lo = 0;
    let hi = this.barTimes.length - 1;
    let ans = this.barTimes[0] ?? t;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const v = this.barTimes[mid] ?? 0;
      if (v <= t) {
        ans = v;
        lo = mid + 1;
      } else hi = mid - 1;
    }
    return ans as UTCTimestamp;
  }

  private onFill(f: Fill): void {
    const time = this.barTimeFor(f.ts);
    const chart = this.panel.backtest;
    if (f.reason === "entry") {
      const o = this.orders.get(f.client_id);
      chart.addMarker({
        time,
        position: f.side === "buy" ? "belowBar" : "aboveBar",
        shape: f.side === "buy" ? "arrowUp" : "arrowDown",
        color: cssVar("--color-accent"),
        // No price here: the latest trade's prices are labeled beside its box.
        text: f.side === "buy" ? "B" : "S",
      });
      if (o) {
        const z: TradeZone = {
          id: f.client_id,
          entryTime: time,
          exitTime: null,
          entry: f.price,
          stop: o.stop_loss,
          target: o.take_profit,
        };
        this.zones.set(z.id, z);
        chart.upsertZone(z);
      }
    } else {
      const tp = f.reason === "take_profit";
      chart.addMarker({
        time,
        position: f.side === "sell" ? "aboveBar" : "belowBar",
        shape: "circle",
        color: tp
          ? cssVar("--color-tp")
          : f.reason === "stop_loss"
            ? cssVar("--color-sl")
            : cssVar("--color-text-muted"),
        text: tp ? "TP" : f.reason === "stop_loss" ? "SL" : "X",
      });
      const z = this.zones.get(f.client_id);
      if (z) {
        const closed = { ...z, exitTime: time };
        this.zones.set(z.id, closed);
        chart.upsertZone(closed);
      }
    }
    this.panel.zonesLegend.textContent = String(this.zones.size);
    this.sink.onFill(f);
  }

  private finish(summary: BacktestStats | MonteCarloSummary): void {
    this.done = true;
    this.panel.backtest.fit();
    const mode = this.info?.mode ?? ("runs" in summary ? "monte_carlo" : "prior_data");
    this.panel.status.textContent = `Complete: ${plural(this.trades.length, "trade")}`;
    this.panel.status.dataset.state = "done";
    this.panel.setBacktestInfo(this.subtitle(), this.statsLine());
    this.sink.onSummary(mode, summary, this.trades);
    this.ctx.journal(
      "backtest",
      `${mode === "monte_carlo" ? "Monte Carlo" : "Replay"} of ${this.info?.strategy ?? "strategy"}: ${plural(this.trades.length, "trade")} shown`,
    );
    this.stop();
  }

  private fail(message: string): void {
    this.done = true;
    this.panel.status.textContent = "Failed";
    this.panel.status.dataset.state = "error";
    this.sink.onError(message);
    this.stop();
  }

  private progress(): void {
    const total = this.info?.bars_total ?? 0;
    const label = this.info?.mode === "monte_carlo" ? "Monte Carlo" : "Replay";
    if (!this.done) {
      this.panel.status.textContent = `${label} ${this.barTimes.length}/${total || "?"}`;
    }
    this.panel.setBacktestInfo(this.subtitle(), this.statsLine());
  }

  private statsLine(): string {
    const wins = this.trades.filter((t) => t.pnl_usd > 0).length;
    const net = this.trades.reduce((a, t) => a + t.pnl_usd, 0);
    return ChartPanel.statsLine(
      this.barTimes.length,
      this.info?.bars_total ?? 0,
      this.trades.length,
      wins,
      net,
    );
  }

  private subtitle(): string {
    const i = this.info;
    if (!i) return "";
    if (i.mode === "monte_carlo") {
      return `Monte Carlo of ${i.strategy}, one simulated session shown${i.seed != null ? `, seed ${i.seed}` : ""}`;
    }
    return `Replay of ${i.strategy}${i.date ? ` on ${i.date}` : ""}, prior data, simulated fills`;
  }
}
