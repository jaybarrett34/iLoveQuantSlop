/** App header: brand, tab strip, backend connection dot and account chip. */

import type { Ctx, TabId } from "../app/context";
import { button, h } from "../lib/dom";
import { ConnectionsDialog } from "./ConnectionsDialog";

export const TABS: readonly { id: TabId; label: string }[] = [
  { id: "desk", label: "Desk" },
  { id: "strategies", label: "Strategies" },
  { id: "results", label: "Results" },
  { id: "labels", label: "Labels" },
  { id: "journal", label: "Journal" },
];

export class Header {
  readonly el: HTMLElement;
  private readonly tabs = new Map<TabId, HTMLButtonElement>();

  constructor(ctx: Ctx, onTab: (id: TabId) => void, onAbout: () => void) {
    const strip = h("nav", { class: "tabs", role: "tablist", aria: { label: "Sections" } });
    for (const t of TABS) {
      const b = h("button", {
        class: "tab",
        role: "tab",
        text: t.label,
        attrs: { type: "button", id: `tab-${t.id}` },
        aria: { selected: "false", controls: `view-${t.id}` },
      });
      b.addEventListener("click", () => onTab(t.id));
      this.tabs.set(t.id, b);
      strip.appendChild(b);
    }

    const dot = h("span", { class: "conn-dot", role: "status", aria: { label: "Backend status" } });
    const dotLabel = h("span", { class: "conn-label" });
    ctx.conn.subscribe((c) => {
      dot.dataset.phase = c.phase;
      const text = c.phase === "up" ? "Connected" : c.phase === "down" ? "Offline" : "Connecting";
      dot.title = c.detail ? `${text}: ${c.detail}` : text;
      dot.setAttribute("aria-label", `Backend ${text.toLowerCase()}`);
      dotLabel.textContent = text;
    });

    const chip = h("span", { class: "account-chip", aria: { label: "Account" } });
    ctx.desk.subscribe((s) => {
      const a = s?.account;
      chip.textContent = a ? `${a.name}  ${a.kind.toUpperCase().replace("_", " ")}` : "No account";
      chip.dataset.kind = a?.kind ?? "none";
    });

    const conns = new ConnectionsDialog(ctx);
    const connBtn = button("Connections", () => conns.show(), "ghost", {
      class: "conn-btn",
      aria: { label: "Connections" },
    });
    const modeChip = h("span", { class: "mode-chip", aria: { label: "Trading mode" } });
    ctx.liveBroker.subscribe((live) => {
      modeChip.textContent = live ? "LIVE" : "PRACTICE";
      modeChip.dataset.mode = live ? "live" : "practice";
    });

    this.el = h(
      "header",
      { class: "app-header" },
      h("div", { class: "brand", text: "iLoveQuantSlop" }),
      strip,
      h(
        "div",
        { class: "header-right" },
        h("span", { class: "conn" }, dot, dotLabel),
        modeChip,
        chip,
        connBtn,
        button("About", onAbout, "ghost", { aria: { label: "About" } }),
      ),
    );
  }

  select(id: TabId): void {
    for (const [k, b] of this.tabs) b.setAttribute("aria-selected", String(k === id));
  }
}
