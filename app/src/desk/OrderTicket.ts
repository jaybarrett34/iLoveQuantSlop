/**
 * Manual order ticket under the chart: Buy/Sell, qty, limit, stop and target in ticks.
 * Clicking the chart sets the limit. Every order goes through the same server path as
 * the assistant's: POST /orders/draft (guardrail), then POST /orders/approve.
 *
 * Practice: Place drafts and sends in one click (the simulated broker fills it).
 * Live: Place only drafts; a second, explicit "Send live order" click is required.
 */

import type { Ctx } from "../app/context";
import type { Side, TicketView } from "../api/types";
import { Segmented, button, h } from "../lib/dom";
import { TICK, TICK_VALUE, price, sideLabel, usd } from "../lib/format";

const DEFAULTS = { qty: 1, stopTicks: 40, targetTicks: 80 };

function numInput(label: string, value: number, step: number, min: number): HTMLInputElement {
  return h("input", {
    class: "input input-num mono",
    attrs: { type: "number", value, step, min, inputmode: "decimal" },
    aria: { label },
  });
}

export class OrderTicket {
  readonly el: HTMLElement;
  private readonly side: Segmented<Side>;
  private readonly qty = numInput("Quantity", DEFAULTS.qty, 1, 1);
  private readonly limit = numInput("Limit price", 0, TICK, 0);
  private readonly stop = numInput("Stop, ticks", DEFAULTS.stopTicks, 1, 1);
  private readonly target = numInput("Target, ticks", DEFAULTS.targetTicks, 1, 1);
  private readonly placeBtn: HTMLButtonElement;
  private readonly confirmBtn: HTMLButtonElement;
  private readonly risk: HTMLElement;
  private readonly state: HTMLElement;
  private pending: TicketView | null = null;
  private touched = false;

  constructor(private readonly ctx: Ctx) {
    this.side = new Segmented<Side>(
      "Side",
      [
        { value: "buy", label: "Buy" },
        { value: "sell", label: "Sell" },
      ],
      "buy",
      () => this.changed(),
      "seg-sm seg-side",
    );
    this.placeBtn = button("Place", () => void this.place(), "primary", { class: "place-btn" });
    this.confirmBtn = button("Send live order", () => void this.sendLive(), "danger", {
      hidden: true,
    });
    this.risk = h("span", { class: "ticket-risk mono muted" });
    this.state = h("span", { class: "ticket-state muted", role: "status" });
    for (const i of [this.qty, this.stop, this.target]) {
      i.addEventListener("input", () => this.changed());
    }
    this.limit.addEventListener("input", () => {
      this.touched = true;
      this.changed();
    });

    const field = (label: string, input: HTMLElement) =>
      h("label", { class: "ticket-field" }, h("span", { class: "muted", text: label }), input);

    this.el = h(
      "div",
      { class: "order-ticket", data: { panel: "order-ticket" }, aria: { label: "Order ticket" } },
      this.side.el,
      field("Qty", this.qty),
      field("Limit", this.limit),
      field("SL ticks", this.stop),
      field("TP ticks", this.target),
      this.risk,
      h("span", { class: "spacer" }),
      this.state,
      this.confirmBtn,
      this.placeBtn,
    );

    ctx.bus.on("chart-price", (p) => {
      this.limit.value = p.toFixed(2);
      this.touched = true;
      this.changed();
    });
    ctx.desk.subscribe((s) => {
      if (!this.touched && s?.last_price) this.limit.value = s.last_price.toFixed(2);
      this.renderRisk();
    });
    ctx.liveBroker.subscribe((live) => {
      this.el.dataset.live = String(live);
      this.placeBtn.textContent = live ? "Draft live order" : "Place";
      this.changed();
    });
  }

  private get values() {
    const limit = Number(this.limit.value);
    const qty = Math.max(1, Math.round(Number(this.qty.value) || 1));
    const sl = Math.max(1, Math.round(Number(this.stop.value) || DEFAULTS.stopTicks)) * TICK;
    const tp = Math.max(1, Math.round(Number(this.target.value) || DEFAULTS.targetTicks)) * TICK;
    const dir = this.side.value === "buy" ? 1 : -1;
    return {
      side: this.side.value,
      qty,
      price: limit,
      stop_loss: limit - dir * sl,
      take_profit: limit + dir * tp,
    };
  }

  private changed(): void {
    this.pending = null;
    this.confirmBtn.hidden = true;
    this.state.textContent = "";
    this.renderRisk();
  }

  private renderRisk(): void {
    const v = this.values;
    if (!v.price) {
      this.risk.textContent = "";
      return;
    }
    const riskUsd = (Math.abs(v.price - v.stop_loss) / TICK) * TICK_VALUE * v.qty;
    const rewardUsd = (Math.abs(v.take_profit - v.price) / TICK) * TICK_VALUE * v.qty;
    this.risk.textContent = `SL ${price(v.stop_loss)}  TP ${price(v.take_profit)}  risk ${usd(riskUsd, false)} / ${usd(rewardUsd, false)}`;
  }

  private async draft(): Promise<TicketView | null> {
    const v = this.values;
    if (!(v.price > 0)) {
      this.state.textContent = "Set a limit price (click the chart).";
      return null;
    }
    const t = await this.ctx.api.draftOrder({ ...v, source: "human", note: "manual ticket" });
    if (!t.verdict.passed) {
      const why = t.verdict.checks.filter((c) => !c.passed).map((c) => c.reason);
      this.state.textContent = `Blocked: ${why.join("; ")}`;
      return null;
    }
    return t;
  }

  private async place(): Promise<void> {
    this.placeBtn.disabled = true;
    try {
      const t = await this.draft();
      if (!t) return;
      if (this.ctx.liveBroker.get()) {
        this.pending = t;
        this.state.textContent = `Live: ${sideLabel(t.ticket.side)} ${t.ticket.qty} @ ${price(t.ticket.price)}. Confirm to send.`;
        this.confirmBtn.hidden = false;
        return;
      }
      await this.send(t);
    } catch (err) {
      this.state.textContent = `Not sent: ${(err as Error).message}`;
    } finally {
      this.placeBtn.disabled = false;
    }
  }

  private async sendLive(): Promise<void> {
    if (!this.pending) return;
    this.confirmBtn.disabled = true;
    try {
      await this.send(this.pending);
    } finally {
      this.confirmBtn.disabled = false;
      this.confirmBtn.hidden = true;
      this.pending = null;
    }
  }

  private async send(t: TicketView): Promise<void> {
    const res = await this.ctx.api.approve(t.ticket.client_id);
    await this.ctx.refreshDesk();
    this.state.textContent = res.accepted ? "Working" : res.message || "Refused";
    if (res.accepted) {
      const tk = t.ticket;
      this.ctx.journal("order", `Manual ${sideLabel(tk.side)} ${tk.qty} limit ${price(tk.price)}`);
    }
  }
}
