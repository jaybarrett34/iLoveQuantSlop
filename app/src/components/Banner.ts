/** "Backend unreachable" banner and transient toasts. The app never shows a blank screen. */

import type { Ctx } from "../app/context";
import { button, h } from "../lib/dom";

export class BackendBanner {
  readonly el: HTMLElement;
  private readonly msg: HTMLElement;
  private readonly log: HTMLPreElement;

  constructor(private readonly ctx: Ctx) {
    this.msg = h("span", { class: "banner-msg" });
    this.log = h("pre", { class: "banner-log", hidden: true });
    const details = button(
      "Details",
      () => {
        this.log.hidden = !this.log.hidden;
      },
      "ghost",
    );
    const restart = button("Restart backend", () => void this.restart(), "secondary");
    this.el = h(
      "div",
      { class: "banner", role: "alert", hidden: true, aria: { label: "Backend unreachable" } },
      h(
        "div",
        { class: "banner-row" },
        this.msg,
        h("span", { class: "banner-actions" }, details, restart),
      ),
      this.log,
    );
    ctx.conn.subscribe(() => this.render());
    ctx.backend.subscribe(() => this.render());
  }

  private render(): void {
    const c = this.ctx.conn.get();
    const b = this.ctx.backend.get();
    const down = c.phase === "down";
    this.el.hidden = !down;
    if (!down) return;
    const url = this.ctx.api.baseUrl;
    let text = `Backend unreachable at ${url}. Retrying every second.`;
    if (b?.phase === "failed") text = `Backend failed to start: ${b.detail}`;
    else if (b?.phase === "restarting")
      text = `Backend stopped. Restarting (attempt ${b.restarts}).`;
    else if (b?.phase === "starting") text = `Starting backend at ${url}.`;
    this.msg.textContent = text;
    const lines = [b?.command ? `command: ${b.command}` : "", ...(b?.logTail ?? []), c.detail];
    this.log.textContent = lines.filter(Boolean).join("\n");
  }

  private async restart(): Promise<void> {
    this.ctx.backend.set(await this.ctx.bridge.restartBackend());
  }
}

export class Toasts {
  readonly el: HTMLElement;

  constructor(ctx: Ctx) {
    this.el = h("div", { class: "toasts", aria: { live: "polite" } });
    ctx.bus.on("toast", ({ text, tone }) => this.show(text, tone ?? "info"));
  }

  show(text: string, tone: "info" | "error"): void {
    const t = h("div", {
      class: `toast toast-${tone}`,
      role: tone === "error" ? "alert" : "status",
      text,
    });
    this.el.appendChild(t);
    setTimeout(() => t.remove(), tone === "error" ? 7000 : 3500);
  }
}
