/** Bottom bar shown on every tab: price, position, working order, day P&L, kill switches. */

import type { Ctx } from "../app/context";
import type { BracketOrder, DeskState } from "../api/types";
import { button, h } from "../lib/dom";
import { TICK, TICK_VALUE, plural, price, sideLabel, usd } from "../lib/format";

const POINT_VALUE = TICK_VALUE / TICK;

function cell(label: string): { el: HTMLElement; value: HTMLElement } {
  const value = h("span", { class: "lob-value" });
  const el = h("div", { class: "lob-cell" }, h("span", { class: "lob-label", text: label }), value);
  value.setAttribute("aria-label", label);
  return { el, value };
}

export function workingText(w: BracketOrder[]): string {
  const first = w[0];
  if (!first) return "None";
  const more = w.length > 1 ? ` +${w.length - 1}` : "";
  return `${sideLabel(first.side)} ${first.qty} @ ${price(first.price)}  SL ${price(first.stop_loss)}  TP ${price(first.take_profit)}${more}`;
}

export class LiveOrdersBar {
  readonly el: HTMLElement;

  constructor(private readonly ctx: Ctx) {
    const last = cell("Last");
    const pos = cell("Position");
    const working = cell("Working");
    const pnl = cell("Day P&L");
    const open = cell("Open P&L");
    const realized = cell("Realized");
    const balance = cell("Balance");
    const auto = cell("Auto-approve");
    working.el.classList.add("lob-working");

    const cancel = button("Cancel all", () => void this.run("cancel"));
    const flat = button("Flatten", () => void this.run("flatten"), "danger");

    this.el = h(
      "footer",
      {
        class: "live-orders",
        role: "region",
        data: { panel: "live-orders" },
        aria: { label: "Live orders" },
      },
      h(
        "div",
        { class: "lob-cells" },
        last.el,
        pos.el,
        working.el,
        open.el,
        realized.el,
        pnl.el,
        balance.el,
        auto.el,
      ),
      h("div", { class: "lob-actions" }, cancel, flat),
    );

    const cells = { last, pos, working, pnl, open, realized, balance, auto };
    ctx.desk.subscribe((s) => this.render(s, cells));
    // Open P&L follows every tick, not just the state polls.
    ctx.bus.on("live-bar", (b) => {
      last.value.textContent = price(b.c);
      const s = ctx.desk.get();
      if (s && s.position_qty !== 0 && s.position_avg !== null) {
        const v = (b.c - s.position_avg) * s.position_qty * POINT_VALUE;
        open.value.textContent = usd(v);
        open.value.dataset.sign = v > 0 ? "up" : v < 0 ? "down" : "flat";
      }
    });
  }

  private render(
    s: DeskState | null,
    c: Record<
      "last" | "pos" | "working" | "pnl" | "open" | "realized" | "balance" | "auto",
      { value: HTMLElement }
    >,
  ): void {
    if (!s) {
      for (const k of Object.values(c)) k.value.textContent = "--";
      return;
    }
    if (s.last_price !== null) c.last.value.textContent = price(s.last_price);
    c.pos.value.textContent =
      s.position_qty === 0
        ? "Flat"
        : `${s.position_qty > 0 ? "Long" : "Short"} ${Math.abs(s.position_qty)} @ ${price(s.position_avg)}`;
    c.working.value.textContent = workingText(s.working);
    const signed = (el: HTMLElement, v: number): void => {
      el.textContent = usd(v);
      el.dataset.sign = v > 0 ? "up" : v < 0 ? "down" : "flat";
    };
    signed(c.pnl.value, s.day_pnl_usd);
    signed(c.open.value, s.unrealized_pnl_usd ?? 0);
    signed(c.realized.value, s.realized_pnl_usd ?? 0);
    const trades = s.trades_today ?? 0;
    c.realized.value.title = `${plural(trades, "trade")} today, fees ${usd(s.fees_usd ?? 0)}`;
    c.balance.value.textContent = s.account ? usd(s.account.balance, false) : "--";
    c.auto.value.textContent = s.auto_approve ? `On (${s.auto_approved_today} today)` : "Off";
  }

  private async run(action: "cancel" | "flatten"): Promise<void> {
    try {
      if (action === "cancel") {
        const r = await this.ctx.api.cancelAll();
        this.ctx.journal("order", `Cancelled ${plural(r.cancelled, "working order")}`);
      } else {
        const r = await this.ctx.api.flatten();
        this.ctx.journal("order", `Flattened (${plural(r.fills.length, "fill")})`);
      }
      await this.ctx.refreshDesk();
    } catch (err) {
      const what = action === "cancel" ? "Cancel all" : "Flatten";
      this.ctx.toast(`${what} failed: ${(err as Error).message}`, "error");
    }
  }
}
