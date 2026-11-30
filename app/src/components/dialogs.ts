/** About (with the TradingView NOTICE) and Settings dialogs. */

import type { Ctx } from "../app/context";
import { Switch, button, h } from "../lib/dom";
import { plural } from "../lib/format";
import { Modal } from "./Modal";

/** NOTICE text from TradingView Lightweight Charts (Apache 2.0), reproduced as its license asks. */
export const LIGHTWEIGHT_CHARTS_NOTICE =
  "TradingView Lightweight Charts\nCopyright (c) 2025 TradingView, Inc. https://www.tradingview.com/";

export class AboutDialog extends Modal {
  private readonly info: HTMLElement;

  constructor(private readonly ctx: Ctx) {
    super("About iLoveQuantSlop", "dialog-md");
    this.info = h("div", { class: "about-info mono" });
    const link = (label: string, url: string) => {
      const a = h("a", { text: label, attrs: { href: url } });
      a.addEventListener("click", (e) => {
        e.preventDefault();
        void ctx.bridge.openExternal(url);
      });
      return a;
    };
    this.body.append(
      h("p", {
        text: "A desk, backtester and evaluation workbench that asks one question: can a language model read the MNQ tape well enough to beat a coin flip after costs?",
      }),
      this.info,
      h("h3", { class: "about-h", text: "Charts" }),
      h(
        "p",
        {},
        "Charts are rendered with ",
        link("TradingView Lightweight Charts", "https://www.tradingview.com/"),
        " (Apache License 2.0).",
      ),
      h("pre", {
        class: "notice",
        aria: { label: "Lightweight Charts notice" },
        text: LIGHTWEIGHT_CHARTS_NOTICE,
      }),
      h("h3", { class: "about-h", text: "Credits" }),
      h(
        "ul",
        { class: "about-list" },
        h("li", {
          text: "Historical bars: Databento (CME Globex MNQ, OHLCV 1m). Live bars: ProjectX.",
        }),
        h("li", { text: "Research notes and conventions: trade-tape (MIT, same author)." }),
        h("li", {
          text: "Fonts: Barlow, Barlow Condensed and JetBrains Mono (SIL Open Font License 1.1), bundled.",
        }),
        h("li", {
          text: "Fills in backtests come from a seeded simulated intrabar path and are labeled as simulated.",
        }),
      ),
    );
    this.actions.append(button("Close", () => this.close(), "secondary"));
  }

  async show(): Promise<void> {
    const c = await this.ctx.bridge.config();
    this.info.textContent = `Version ${c.version}   Electron ${c.electron}   Backend ${c.backendUrl}`;
    this.open();
  }
}

/** Settings: offline mode (cache-only providers) and backend process status. */
export class SettingsDialog extends Modal {
  private readonly offline: Switch;
  private readonly status: HTMLElement;
  private readonly note: HTMLElement;

  constructor(private readonly ctx: Ctx) {
    super("Settings", "dialog-sm");
    this.offline = new Switch("Offline mode", (on) => void this.setOffline(on));
    ctx.offline.subscribe((on) => this.offline.set(on));
    this.status = h("div", { class: "mono settings-status" });
    this.note = h("p", { class: "form-error", role: "status" });
    this.body.append(
      h("div", { class: "setting-row" }, this.offline.el),
      h("p", {
        class: "muted",
        text: "Offline mode answers only from the response cache. No provider calls are made.",
      }),
      this.note,
      h("h3", { class: "about-h", text: "Backend" }),
      this.status,
    );
    this.actions.append(
      button("Restart backend", () => void this.restart(), "secondary"),
      button("Close", () => this.close(), "secondary"),
    );
    ctx.backend.subscribe(() => this.renderStatus());
    ctx.conn.subscribe(() => this.renderStatus());
  }

  show(): void {
    this.note.textContent = "";
    this.renderStatus();
    this.open();
  }

  private async setOffline(on: boolean): Promise<void> {
    try {
      const res = await this.ctx.api.setOffline(on);
      if (res === null) {
        this.offline.set(this.ctx.offline.get());
        this.note.textContent = "This backend does not support offline mode.";
        return;
      }
      this.ctx.offline.set(res.enabled);
      this.ctx.journal("system", `Offline mode ${res.enabled ? "on" : "off"}`);
    } catch (err) {
      this.offline.set(this.ctx.offline.get());
      this.note.textContent = `Not changed: ${(err as Error).message}`;
    }
  }

  private renderStatus(): void {
    const b = this.ctx.backend.get();
    const c = this.ctx.conn.get();
    this.status.textContent = [
      `URL ${this.ctx.api.baseUrl}`,
      `Health ${c.phase}`,
      b ? `Process ${b.phase}${b.restarts ? `, ${plural(b.restarts, "restart")}` : ""}` : "",
      b?.command ? `Command ${b.command}` : "",
    ]
      .filter(Boolean)
      .join("\n");
  }

  private async restart(): Promise<void> {
    this.ctx.backend.set(await this.ctx.bridge.restartBackend());
  }
}
