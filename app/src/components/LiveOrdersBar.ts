/** Bottom bar shown on every tab: price, position, working order, day P&L, kill switches. */

import type { Ctx } from "../app/context";
import type { BracketOrder, DeskState } from "../api/types";
import { button, h } from "../lib/dom";
import { price, sideLabel, usd } from "../lib/format";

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
      h("div", { class: "lob-cells" }, last.el, pos.el, working.el, pnl.el, auto.el),
      h("div", { class: "lob-actions" }, cancel, flat),
    );

    ctx.desk.subscribe((s) => this.render(s, { last, pos, working, pnl, auto }));
    ctx.bus.on("live-bar", (b) => {
      last.value.textContent = price(b.c);
    });
  }

  private render(
    s: DeskState | null,
    c: Record<"last" | "pos" | "working" | "pnl" | "auto", { value: HTMLElement }>,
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
    c.pnl.value.textContent = usd(s.day_pnl_usd);
    c.pnl.value.dataset.sign = s.day_pnl_usd > 0 ? "up" : s.day_pnl_usd < 0 ? "down" : "flat";
    c.auto.value.textContent = s.auto_approve ? `On (${s.auto_approved_today} today)` : "Off";
  }

  private async run(action: "cancel" | "flatten"): Promise<void> {
    try {
      if (action === "cancel") {
        const r = await this.ctx.api.cancelAll();
        this.ctx.journal(
          "order",
          `Cancelled ${r.cancelled} working order${r.cancelled === 1 ? "" : "s"}`,
        );
      } else {
        const r = await this.ctx.api.flatten();
        this.ctx.journal(
          "order",
          `Flattened (${r.fills.length} fill${r.fills.length === 1 ? "" : "s"})`,
        );
      }
      await this.ctx.refreshDesk();
    } catch (err) {
      const what = action === "cancel" ? "Cancel all" : "Flatten";
      this.ctx.toast(`${what} failed: ${(err as Error).message}`, "error");
    }
  }
}
