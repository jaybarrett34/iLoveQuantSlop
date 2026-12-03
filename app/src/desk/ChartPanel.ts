/**
 * Left side of the Desk: symbol header, Practice/Live | Backtest switch, timeframe, EMA
 * config, the two charts (both stay mounted; the hidden one keeps its data), a stats line
 * and the manual order ticket.
 *
 * The first mode reads "Practice" unless a ProjectX account is connected with order
 * sending on (health.live_broker); only then does it read "Live". Volume is shown only
 * from a real feed: the synthetic feed's volume is not market volume.
 */

import type { Ctx } from "../app/context";
import { BarBook } from "../chart/aggregate";
import type { PriceLineSpec } from "../chart/PriceChart";
import { PriceChart } from "../chart/PriceChart";
import { Segmented, h } from "../lib/dom";
import { OrderTicket } from "./OrderTicket";
import { price, usd } from "../lib/format";

export type DeskMode = "live" | "backtest";
type Tf = "1m" | "5m";

export class ChartPanel {
  readonly el: HTMLElement;
  readonly live: PriceChart;
  readonly backtest: PriceChart;
  readonly modeSwitch: Segmented<DeskMode>;
  readonly status: HTMLElement;
  readonly zonesLegend: HTMLElement;
  private readonly lastEl: HTMLElement;
  private readonly changeEl: HTMLElement;
  private readonly subtitle: HTMLElement;
  private readonly stats: HTMLElement;
  private readonly liveHost: HTMLElement;
  private readonly btHost: HTMLElement;
  private readonly tfSwitch: Segmented<Tf>;
  private readonly empty: HTMLElement;
  private readonly book = new BarBook();
  private tf: Tf = "1m";
  private mode: DeskMode = "live";
  private btSubtitle = "No backtest yet. Ask the assistant to replay a strategy.";
  private btStats = "";
  private loaded = false;
  private readonly emaInput: HTMLInputElement;
  private readonly modeLabel: HTMLElement;

  constructor(private readonly ctx: Ctx) {
    this.lastEl = h("span", { class: "sym-last mono", aria: { label: "Last price" }, text: "--" });
    this.changeEl = h("span", { class: "sym-change mono" });
    this.subtitle = h("span", { class: "sym-sub" });
    this.modeSwitch = new Segmented<DeskMode>(
      "Chart mode",
      [
        { value: "live", label: "Live" },
        { value: "backtest", label: "Backtest" },
      ],
      "live",
      (m) => this.setMode(m),
    );
    this.modeLabel = this.modeSwitch.el.querySelector<HTMLElement>("[role=radio]")!;
    this.emaInput = h("input", {
      class: "input input-ema mono",
      attrs: { value: ctx.chart.get().emas.join(","), spellcheck: "false" },
      aria: { label: "EMA lengths, comma separated" },
      title: "EMA lengths, comma separated (up to 6). Empty hides them.",
    });
    this.emaInput.addEventListener("change", () => this.setEmas(this.emaInput.value));
    this.tfSwitch = new Segmented<Tf>(
      "Timeframe",
      [
        { value: "1m", label: "1m" },
        { value: "5m", label: "5m" },
      ],
      "1m",
      (tf) => this.setTimeframe(tf),
      "seg-sm",
    );

    this.liveHost = h("div", { class: "chart-host", aria: { label: "Live chart" }, role: "img" });
    this.btHost = h("div", {
      class: "chart-host",
      aria: { label: "Backtest chart" },
      role: "img",
      hidden: true,
    });
    this.empty = h("div", { class: "chart-empty", text: "Waiting for market data" });
    this.status = h("span", {
      class: "bt-status",
      role: "status",
      aria: { label: "Backtest progress" },
    });
    this.zonesLegend = h("span", {
      class: "bt-zones mono",
      aria: { label: "Trade zones" },
      text: "0",
    });
    this.stats = h("div", { class: "chart-stats mono", aria: { label: "Chart stats" } });

    this.el = h(
      "section",
      { class: "chart-panel panel", data: { panel: "chart" }, aria: { label: "Chart" } },
      h(
        "div",
        { class: "chart-head" },
        h(
          "div",
          { class: "sym" },
          h("span", { class: "sym-name", text: "MNQ" }),
          this.lastEl,
          this.changeEl,
          this.subtitle,
        ),
        h(
          "div",
          { class: "chart-controls" },
          this.modeSwitch.el,
          this.tfSwitch.el,
          h(
            "label",
            { class: "ema-pick" },
            h("span", { class: "muted", text: "EMA" }),
            this.emaInput,
          ),
        ),
      ),
      h("div", { class: "chart-body" }, this.liveHost, this.btHost, this.empty),
      h(
        "div",
        { class: "chart-foot" },
        this.stats,
        h(
          "span",
          { class: "bt-legend", data: { mode: "backtest" } },
          this.status,
          h("span", { class: "bt-zones-label", text: "Zones" }),
          this.zonesLegend,
        ),
      ),
    );

    this.live = new PriceChart(this.liveHost);
    this.backtest = new PriceChart(this.btHost);
    this.live.setEmas(ctx.chart.get().emas);
    this.backtest.setEmas(ctx.chart.get().emas);
    this.live.onPriceClick((p) => ctx.bus.emit("chart-price", p));
    const ticket = new OrderTicket(ctx);
    this.el.appendChild(ticket.el);
    ctx.liveBroker.subscribe((live) => {
      this.modeLabel.textContent = live ? "Live" : "Practice";
      this.el.dataset.broker = live ? "live" : "practice";
      this.render();
    });
    ctx.feed.subscribe(() => this.renderLiveHeader());

    // Reload history whenever the backend comes (back) up: a restart or a slow
    // gateway login can leave the first request empty.
    let prev: string | null = null;
    ctx.conn.subscribe((c) => {
      if (c.phase === "up" && prev !== "up") void this.loadHistory();
      prev = c.phase;
    });
    // Safety net: if the chart is still thin (gateway hiccup, sleep/wake), refetch.
    setInterval(() => {
      if (ctx.conn.get().phase === "up" && !this.fetching && this.book.size < ChartPanel.MIN_HISTORY)
        void this.loadHistory();
    }, 30_000);
    ctx.bus.on("live-bar", (b) => {
      this.book.push(b);
      const cur = this.book.current(this.tfMinutes);
      if (cur) this.live.pushBar(cur);
      this.renderLiveHeader();
    });
    ctx.desk.subscribe(() => this.renderLines());
    ctx.pending.subscribe(() => this.renderLines());
    this.live.onLineDrag((id, p) => void this.onLineDrag(id, p));
    this.render();
  }

  get currentMode(): DeskMode {
    return this.mode;
  }

  setMode(m: DeskMode): void {
    this.mode = m;
    this.modeSwitch.set(m);
    this.liveHost.hidden = m !== "live";
    this.btHost.hidden = m !== "backtest";
    this.el.dataset.mode = m;
    this.render();
  }

  setBacktestInfo(subtitle: string, stats: string): void {
    this.btSubtitle = subtitle;
    this.btStats = stats;
    this.render();
  }

  private get tfMinutes(): number {
    return this.tf === "5m" ? 5 : 1;
  }

  private setEmas(raw: string): void {
    const emas = raw
      .split(/[\s,]+/)
      .map((x) => Math.round(Number(x)))
      .filter((n) => Number.isFinite(n) && n >= 2 && n <= 500)
      .slice(0, 6);
    this.emaInput.value = emas.join(",");
    this.ctx.chart.set({ ...this.ctx.chart.get(), emas });
    this.live.setEmas(emas);
    this.backtest.setEmas(emas);
  }

  private setTimeframe(tf: Tf): void {
    this.tf = tf;
    this.ctx.chart.set({ ...this.ctx.chart.get(), timeframe: tf });
    this.live.setBars(this.book.all(this.tfMinutes));
    this.render();
  }

  private historyRun = 0;

  /** Fetch history, retrying with backoff until it is more than a handful of bars. */
  private async loadHistory(): Promise<void> {
    const run = ++this.historyRun;
    this.fetching = true;
    try {
      await this.fetchHistory(run);
    } finally {
      if (run === this.historyRun) this.fetching = false;
    }
  }

  private fetching = false;

  private async fetchHistory(run: number): Promise<void> {
    for (let attempt = 0; attempt < ChartPanel.HISTORY_TRIES; attempt++) {
      if (run !== this.historyRun) return;
      try {
        const { bars } = await this.ctx.api.bars(390);
        if (bars.length) {
          this.book.load(bars);
          this.live.setBars(this.book.all(this.tfMinutes));
          this.loaded = true;
          this.renderLiveHeader();
          this.render();
        }
        if (bars.length >= ChartPanel.MIN_HISTORY) return;
      } catch (err) {
        this.empty.textContent = `Could not load bars: ${(err as Error).message}`;
        this.render();
      }
      await new Promise((r) => setTimeout(r, Math.min(1000 * 2 ** attempt, 15_000)));
    }
  }

  private static readonly HISTORY_TRIES = 8;
  private static readonly MIN_HISTORY = 30;

  /**
   * Lines on the live chart: what is working at the broker (draggable when the broker
   * can modify it), the position's average, and the pending ticket's draft levels.
   */
  private renderLines(): void {
    const s = this.ctx.desk.get();
    const lines: PriceLineSpec[] = [];
    if (s?.lines) {
      for (const l of s.lines) {
        const label = { entry: `${l.side === "buy" ? "BUY" : "SELL"} LMT ${l.qty}`, stop: "SL", target: "TP" }[l.kind];
        lines.push({ price: l.price, title: label, kind: l.kind, id: l.order_id || undefined });
      }
    } else {
      const w = s?.working[0];
      if (w?.price != null) {
        lines.push({ price: w.price, title: `${w.side === "buy" ? "BUY" : "SELL"} LMT`, kind: "entry" });
        lines.push({ price: w.stop_loss, title: "SL", kind: "stop" });
        lines.push({ price: w.take_profit, title: "TP", kind: "target" });
      }
    }
    if (s && s.position_qty !== 0 && s.position_avg !== null) {
      const open = s.unrealized_pnl_usd;
      const tag = open === undefined ? "" : ` ${usd(open)}`;
      lines.push({ price: s.position_avg, title: `POS ${s.position_qty}${tag}`, kind: "entry" });
    }
    const t = this.ctx.pending.get()?.ticket;
    if (t && t.price != null) {
      const side = t.side === "buy" ? "BUY" : "SELL";
      lines.push({ price: t.price, title: `DRAFT ${side} ${t.qty}`, kind: "entry", id: "draft:price", draft: true });
      lines.push({ price: t.stop_loss, title: "DRAFT SL", kind: "stop", id: "draft:stop_loss", draft: true });
      lines.push({ price: t.take_profit, title: "DRAFT TP", kind: "target", id: "draft:take_profit", draft: true });
    }
    this.live.setPriceLines(lines);
  }

  private async onLineDrag(id: string, p: number): Promise<void> {
    if (id.startsWith("draft:")) {
      const pending = this.ctx.pending.get();
      if (!pending) return this.renderLines();
      const field = id.slice("draft:".length) as "price" | "stop_loss" | "take_profit";
      const next = { ...pending.ticket, [field]: p };
      const entry = next.price ?? 0;
      const ok =
        next.side === "buy"
          ? next.stop_loss < entry && entry < next.take_profit
          : next.take_profit < entry && entry < next.stop_loss;
      if (!ok) {
        this.ctx.toast("The stop and target must stay on either side of the entry.", "error");
        return this.renderLines();
      }
      this.ctx.editPending(next);
      return;
    }
    try {
      const state = await this.ctx.api.modifyLine(id, p);
      this.ctx.desk.set(state);
      this.ctx.journal("order", `Moved order to ${price(p)}`);
    } catch (err) {
      this.ctx.toast(`Not moved: ${(err as Error).message}`, "error");
      this.renderLines();
    }
  }

  private renderLiveHeader(): void {
    const last = this.book.last;
    if (this.mode !== "live" || !last) return;
    this.lastEl.textContent = price(last.c);
    const first = this.book.first;
    if (first) {
      const ch = last.c - first.o;
      this.changeEl.textContent = `${ch >= 0 ? "+" : ""}${ch.toFixed(2)}`;
      this.changeEl.dataset.sign = ch >= 0 ? "up" : "down";
    }
    const bars = this.book.all(this.tfMinutes);
    const hi = Math.max(...bars.map((b) => b.h));
    const lo = Math.min(...bars.map((b) => b.l));
    const vol = bars.reduce((a, b) => a + (b.v ?? 0), 0);
    const volText =
      this.ctx.synthetic || vol === 0
        ? "Volume n/a (simulated feed)"
        : `Volume ${vol.toLocaleString("en-US")}`;
    this.stats.textContent = `High ${price(hi)}   Low ${price(lo)}   Range ${(hi - lo).toFixed(2)}   ${volText}   Bars ${bars.length}`;
  }

  private render(): void {
    const live = this.mode === "live";
    this.empty.hidden = !live || this.loaded;
    if (live) {
      const feed = this.ctx.synthetic ? "simulated feed, 1 bar per minute" : "ProjectX feed";
      const acct = this.ctx.desk.get()?.account?.kind ?? "paper";
      this.subtitle.textContent = `Micro Nasdaq-100 futures, ${this.tf}, ${acct}, ${feed}`;
      this.renderLiveHeader();
    } else {
      this.subtitle.textContent = this.btSubtitle;
      this.stats.textContent = this.btStats;
      const lastBt = this.backtest.barCount;
      if (!lastBt) this.lastEl.textContent = "--";
    }
  }

  /** Called by the backtest player as bars stream in. */
  setBacktestLast(p: number, startOpen: number): void {
    if (this.mode !== "backtest") return;
    this.lastEl.textContent = price(p);
    const ch = p - startOpen;
    this.changeEl.textContent = `${ch >= 0 ? "+" : ""}${ch.toFixed(2)}`;
    this.changeEl.dataset.sign = ch >= 0 ? "up" : "down";
  }

  static statsLine(bars: number, total: number, trades: number, wins: number, net: number): string {
    const wr = trades ? `${Math.round((wins / trades) * 100)}%` : "--";
    return `Bars ${bars}/${total}   Trades ${trades}   Win ${wr}   Net ${usd(net)}   Fills simulated, stamped to the second`;
  }
}
