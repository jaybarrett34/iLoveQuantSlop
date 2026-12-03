/** Inline cards rendered inside the assistant conversation. */

import type { Ctx } from "../app/context";
import type {
  ApproveResult,
  BacktestMode,
  BacktestStats,
  BracketOrder,
  CheckResult,
  Fill,
  MonteCarloSummary,
  SignalAction,
  TicketView,
  Trade,
} from "../api/types";
import { button, h } from "../lib/dom";
import {
  TICK_VALUE,
  ctTime,
  num,
  pct,
  plural,
  price,
  sideLabel,
  ticks,
  usd,
  words,
} from "../lib/format";

export function card(kicker: string, label: string, ...body: (Node | null)[]): HTMLElement {
  return h(
    "article",
    { class: "card chat-card", aria: { label } },
    h("div", { class: "card-kicker", text: kicker }),
    ...body,
  );
}

function kv(label: string, value: string, mono = true): HTMLElement {
  return h(
    "div",
    { class: "kv" },
    h("span", { class: "kv-k", text: label }),
    h("span", { class: `kv-v ${mono ? "mono" : ""}`, text: value }),
  );
}

function meter(label: string, value: number): HTMLElement {
  const v = Math.max(0, Math.min(1, value));
  return h(
    "div",
    {
      class: "meter",
      role: "meter",
      aria: { label, valuenow: Math.round(v * 100), valuemin: 0, valuemax: 100 },
    },
    h("span", { class: "meter-fill", style: { width: `${v * 100}%` } }),
  );
}

function checksLine(checks: CheckResult[]): string {
  if (!checks.length) return "";
  return checks.map((c) => `${c.name.replaceAll("_", " ")} ${c.passed ? "ok" : "flag"}`).join("  ");
}

// ── signal ──────────────────────────────────────────────────────────────────

export function signalCard(a: SignalAction): HTMLElement {
  const dir = a.call.direction;
  const word = dir === "up" ? "Long bias" : dir === "down" ? "Short bias" : "No edge";
  return card(
    "Signal",
    "Signal",
    h(
      "div",
      { class: "signal-head" },
      h("span", { class: "signal-dir", data: { dir }, text: dir.toUpperCase() }),
      h("span", { class: "signal-word", text: `${word}, next ${a.call.horizon_minutes} min` }),
    ),
    a.calibrated_confidence != null
      ? h(
          "div",
          { class: "signal-conf" },
          h("span", { class: "muted", text: "Calibrated" }),
          meter("Calibrated confidence", a.calibrated_confidence),
          h("span", { class: "mono", text: pct(a.calibrated_confidence) }),
        )
      : null,
    h("p", { class: "signal-why", text: a.call.rationale }),
    a.checks?.length ? h("div", { class: "quiet", text: `Checks: ${checksLine(a.checks)}` }) : null,
    h("div", {
      class: "quiet",
      text: `Stated ${pct(a.call.confidence)}. Calibrated on dev windows.`,
    }),
  );
}

// ── order ticket ────────────────────────────────────────────────────────────

/** The ticket's confidence, labeled by how the server produced it. */
function confidenceLine(a: TicketView): HTMLElement | null {
  if (a.calibrated_confidence == null) return null;
  const text =
    a.calibration === "isotonic"
      ? `Calibrated confidence ${pct(a.calibrated_confidence)}`
      : `Stated confidence ${pct(a.calibrated_confidence)} (uncalibrated, auto-approve off)`;
  return h("div", { class: "quiet", text });
}

/** One error line for the chat: the message, then its code once. */
export function errorText(code: string, message: string): string {
  const prefix = `${code}: `;
  const body = message.startsWith(prefix) ? message.slice(prefix.length) : message;
  return `${body || "Something went wrong"} (${code})`;
}

/** Risk line for a bracket: dollars and ticks at risk, reward and R multiple. */
function riskText(t: BracketOrder): string {
  const entry = t.price ?? 0;
  const riskTicks = ticks(Math.abs(entry - t.stop_loss));
  const rewardTicks = ticks(Math.abs(t.take_profit - entry));
  const risk = riskTicks * TICK_VALUE * t.qty;
  const reward = rewardTicks * TICK_VALUE * t.qty;
  const r = riskTicks ? rewardTicks / riskTicks : 0;
  return `Risk ${usd(risk, false)} (${plural(riskTicks, "tick")}) to make ${usd(reward, false)}, ${num(r, 1)}R`;
}

/** One sentence for reading a ticket aloud. */
export function ticketSpeech(t: BracketOrder): string {
  return `${t.side === "buy" ? "Buy" : "Sell"} ${t.qty} M N Q, limit ${price(t.price)}, stop ${price(t.stop_loss)}, target ${price(t.take_profit)}.`;
}

/**
 * Order ticket with Approve limit / Reject. While unanswered it is the app's pending
 * ticket: its levels show on the chart and can be dragged there, and hands-free voice
 * can confirm it. Approve re-runs the guardrail on the server and sends via
 * POST /orders/approve, with the edited ticket if it was moved.
 */
export class TicketCard {
  readonly el: HTMLElement;
  private readonly approveBtn: HTMLButtonElement;
  private readonly rejectBtn: HTMLButtonElement;
  private readonly state: HTMLElement;
  private readonly head: HTMLElement;
  private readonly grid: HTMLElement;
  private readonly riskEl: HTMLElement;
  private ticket: BracketOrder;
  private edited = false;
  private done = false;
  private unsub: (() => void) | null = null;

  constructor(
    private readonly ctx: Ctx,
    private readonly a: TicketView,
  ) {
    this.ticket = a.ticket;
    const checks = a.verdict.checks;
    const passed = checks.filter((c) => c.passed).length;

    const list = h("ul", { class: "checks" });
    for (const c of checks) {
      list.appendChild(
        h(
          "li",
          { data: { ok: String(c.passed) } },
          h("span", { class: "check-mark", text: c.passed ? "Pass" : "Fail" }),
          h("span", { class: "check-name", text: c.name.replaceAll("_", " ") }),
          h("span", { class: "check-why muted", text: c.reason }),
        ),
      );
    }
    const details = h(
      "details",
      { class: "checks-wrap" },
      h("summary", { text: `Risk checks ${passed}/${checks.length}` }),
      list,
    );

    this.approveBtn = button("Approve limit", () => void this.approve(), "primary");
    this.rejectBtn = button("Reject", () => this.reject(), "secondary");
    this.state = h("span", { class: "ticket-state muted", role: "status" });
    this.head = h("div", { class: "ticket-head" });
    this.grid = h("div", { class: "kv-grid" });
    this.riskEl = h("div", { class: "risk-line" });
    this.renderLevels();

    this.el = card(
      "Order ticket",
      "Order ticket",
      this.head,
      this.grid,
      this.riskEl,
      confidenceLine(a),
      details,
      h("div", { class: "card-actions" }, this.approveBtn, this.rejectBtn, this.state),
    );
    if (a.submitted) {
      this.lock(`Auto-approved, order ${a.submitted.broker_order_id}`);
      this.el.dataset.state = "approved";
      return;
    }
    if (!a.verdict.passed) {
      this.state.textContent = "Guardrail flagged this ticket. Move it on the chart; approve re-checks.";
    } else {
      this.state.textContent = "Drag its lines on the chart to adjust.";
    }
    this.ctx.pending.set({
      ticket: this.ticket,
      approve: () => this.approve(),
      reject: () => this.reject(),
    });
    this.unsub = this.ctx.pending.subscribe((p) => {
      if (this.done || !p || p.ticket.client_id !== this.ticket.client_id) return;
      if (p.ticket !== this.ticket) {
        this.ticket = p.ticket;
        this.edited = true;
        this.renderLevels();
      }
    });
  }

  private renderLevels(): void {
    const t = this.ticket;
    this.head.replaceChildren(
      h("span", { class: "ticket-side", data: { side: t.side }, text: sideLabel(t.side) }),
      h("span", { class: "mono", text: `${t.qty} MNQ limit ${price(t.price)}` }),
    );
    this.grid.replaceChildren(
      kv("Limit", price(t.price)),
      kv("Qty", String(t.qty)),
      kv("Stop", price(t.stop_loss)),
      kv("Target", price(t.take_profit)),
    );
    this.riskEl.textContent = riskText(t);
  }

  /** Stop being the pending ticket. */
  private release(): void {
    this.done = true;
    this.unsub?.();
    this.unsub = null;
    if (this.ctx.pending.get()?.ticket.client_id === this.ticket.client_id) {
      this.ctx.pending.set(null);
    }
  }

  private lock(text: string): void {
    this.approveBtn.disabled = true;
    this.rejectBtn.disabled = true;
    this.state.textContent = text;
  }

  private async approve(): Promise<ApproveResult | null> {
    if (this.done) return null;
    const t = this.ticket;
    this.lock("Sending");
    try {
      const res = await this.ctx.api.approve(t.client_id, this.edited ? t : undefined);
      await this.ctx.refreshDesk();
      if (!res.accepted) {
        this.approveBtn.disabled = false;
        this.rejectBtn.disabled = false;
        this.state.textContent = res.message || "Refused by the guardrail";
        this.el.dataset.state = "refused";
        return res;
      }
      this.release();
      this.lock(res.message || "Working at broker");
      this.el.dataset.state = "approved";
      this.ctx.journal("order", `Approved ${sideLabel(t.side)} ${t.qty} limit ${price(t.price)}`);
      return res;
    } catch (err) {
      this.approveBtn.disabled = false;
      this.rejectBtn.disabled = false;
      this.state.textContent = `Not sent: ${(err as Error).message}`;
      return null;
    }
  }

  /** Local only: an unapproved ticket is never sent, so there is nothing to undo. */
  private reject(): void {
    if (this.done) return;
    this.release();
    this.lock("Rejected");
    this.el.dataset.state = "rejected";
    this.ctx.journal("order", `Rejected ticket ${this.ticket.client_id}`);
  }
}

// ── fills tape ──────────────────────────────────────────────────────────────

export class FillsCard {
  readonly el: HTMLElement;
  private readonly rows: HTMLElement;
  private count = 0;
  private readonly countEl: HTMLElement;

  constructor(title: string) {
    this.rows = h("div", { class: "fills", role: "list", aria: { label: "Fills" } });
    this.countEl = h("span", { class: "muted", text: "0 fills" });
    this.el = card(
      "Fills",
      "Backtest fills",
      h("div", { class: "fills-head" }, h("span", { text: title }), this.countEl),
      this.rows,
      h("div", { class: "quiet", text: "Simulated intrabar path. Times are CT, to the second." }),
    );
  }

  add(f: Fill): void {
    this.count += 1;
    this.countEl.textContent = plural(this.count, "fill");
    this.rows.appendChild(
      h(
        "div",
        { class: "fill-row mono", role: "listitem", data: { reason: f.reason } },
        h("span", { text: ctTime(f.ts) }),
        h("span", { text: `${sideLabel(f.side)} ${f.qty}` }),
        h("span", { text: price(f.price) }),
        h("span", { class: "fill-reason", text: words(f.reason) }),
      ),
    );
  }
}

// ── backtest summary ────────────────────────────────────────────────────────

function rangeBar(p5: number, p50: number, p95: number): HTMLElement {
  const lo = Math.min(p5, 0);
  const hi = Math.max(p95, 0);
  const span = hi - lo || 1;
  const x = (v: number) => `${((v - lo) / span) * 100}%`;
  return h(
    "div",
    { class: "mc-range", aria: { label: "Run P&L range, 5th to 95th percentile" }, role: "img" },
    h("span", { class: "mc-zero", style: { left: x(0) } }),
    h("span", { class: "mc-band", style: { left: x(p5), width: `${((p95 - p5) / span) * 100}%` } }),
    h("span", { class: "mc-mid", style: { left: x(p50) } }),
  );
}

export function summaryCard(
  mode: BacktestMode,
  s: BacktestStats | MonteCarloSummary,
  trades: Trade[],
  strategy: string,
): HTMLElement {
  if (mode === "monte_carlo" && "runs" in s) {
    return card(
      "Monte Carlo summary",
      "Monte Carlo summary",
      h("div", {
        class: "card-title",
        text: `${strategy}: ${plural(s.runs, "simulated session")}`,
      }),
      h(
        "div",
        { class: "kv-grid" },
        kv("Generator", words(s.generator), false),
        kv("Seed", String(s.seed)),
        kv("Trades", String(s.trades)),
        kv("Win rate", pct(s.win_rate)),
        kv("Avg trade", usd(s.avg_usd)),
        kv("Median run", usd(s.p50_run_usd)),
        kv("5th pct run", usd(s.p5_run_usd)),
        kv("95th pct run", usd(s.p95_run_usd)),
      ),
      rangeBar(s.p5_run_usd, s.p50_run_usd, s.p95_run_usd),
      h("div", {
        class: "quiet",
        text: `Chart shows one run (${plural(trades.length, "trade")}). Numbers are computed by the simulator, not the model.`,
      }),
    );
  }
  const b = s as BacktestStats;
  return card(
    "Backtest summary",
    "Backtest summary",
    h("div", {
      class: "card-title",
      text: `${strategy}: ${plural(b.trades, "trade")} on prior data`,
    }),
    h(
      "div",
      { class: "kv-grid" },
      kv("Win rate", `${pct(b.win_rate)} (${b.wins}/${b.trades})`),
      kv("Net", usd(b.net_usd)),
      kv("Avg trade", usd(b.avg_usd)),
      kv("Profit factor", b.profit_factor === null ? "--" : num(b.profit_factor)),
      kv("Max drawdown", usd(-Math.abs(b.max_drawdown_usd))),
      kv("Null p", b.null_p_value == null ? "--" : num(b.null_p_value, 3)),
    ),
    h("div", { class: "quiet", text: "Net of 2.77 ticks per round turn. Fills simulated." }),
  );
}
