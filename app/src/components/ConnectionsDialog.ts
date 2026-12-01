/**
 * Connections: TopstepX (ProjectX API) and the Claude subscription.
 *
 * Both sign-ins happen in a Terminal window the app opens, so the app never sees a key
 * or a password: ProjectX's key is typed hidden and stored in the macOS Keychain; Claude
 * uses its own /login. After either, "Recheck" re-reads GET /connections; a new ProjectX
 * key needs a backend restart to load, which the dialog offers.
 */

import type { Ctx } from "../app/context";
import type { ConnectionsResponse } from "../api/types";
import { button, h, replace } from "../lib/dom";
import { Modal } from "./Modal";

type Row = { status: HTMLElement; detail: HTMLElement; actions: HTMLElement };

function row(title: string, blurb: string): Row & { el: HTMLElement } {
  const status = h("span", { class: "conn-badge" });
  const detail = h("div", { class: "muted mono conn-detail" });
  const actions = h("div", { class: "card-actions" });
  const el = h(
    "section",
    { class: "conn-row" },
    h("div", { class: "conn-row-head" }, h("h3", { class: "about-h", text: title }), status),
    h("p", { class: "muted", text: blurb }),
    detail,
    actions,
  );
  return { el, status, detail, actions };
}

export class ConnectionsDialog extends Modal {
  private readonly px = row(
    "TopstepX (ProjectX API)",
    "Opens Terminal to paste your API key hidden. It is checked by a real login, then stored in the macOS Keychain, never in a file. Orders stay off unless TSX_ALLOW_EXECUTION=1; no automation on a live funded account.",
  );
  private readonly claude = row(
    "Claude subscription",
    "Opens Terminal running the Claude CLI. Type /login and finish in the browser; the desk assistant then runs on your subscription.",
  );
  private readonly note = h("p", { class: "form-error", role: "status" });

  constructor(private readonly ctx: Ctx) {
    super("Connections", "dialog-md");
    this.body.append(this.px.el, this.claude.el, this.note);
    this.actions.append(
      button("Recheck", () => void this.recheck(), "secondary"),
      button("Close", () => this.close(), "secondary"),
    );
    ctx.connections.subscribe((c) => this.render(c));
  }

  show(): void {
    this.note.textContent = "";
    void this.recheck();
    this.open();
  }

  private async recheck(): Promise<void> {
    const c = await this.ctx.refreshConnections();
    if (!c) this.note.textContent = "Backend not reachable.";
  }

  private async terminal(task: "projectx" | "claude-login"): Promise<void> {
    if (!this.ctx.bridge.openTerminal) {
      this.note.textContent =
        task === "projectx"
          ? "Run in a terminal: uv run python -m ilqs.broker.credentials connect"
          : "Run in a terminal: claude, then /login";
      return;
    }
    try {
      await this.ctx.bridge.openTerminal(task);
      this.note.textContent = "Finish in Terminal, then press Recheck.";
    } catch (err) {
      this.note.textContent = `Could not open Terminal: ${(err as Error).message}`;
    }
  }

  private render(c: ConnectionsResponse | null): void {
    if (!c) return;
    const p = c.projectx;
    this.px.status.textContent = p.configured
      ? p.live_feed
        ? "Connected"
        : "Key saved"
      : "Not connected";
    this.px.status.dataset.ok = String(p.configured);
    this.px.detail.textContent = p.configured
      ? [
          `User ${p.user ?? "?"}${p.account ? `, account ${p.account}` : ""} (from ${p.source ?? "?"})`,
          `Live feed ${p.live_feed ? "on" : "off until the backend restarts"}`,
          `Order sending ${p.execution_enabled ? "ON" : "off (practice only)"}`,
        ].join("\n")
      : "Practice mode: simulated feed and simulated fills.";
    replace(
      this.px.actions,
      button(
        p.configured ? "Replace key" : "Connect TopstepX",
        () => void this.terminal("projectx"),
        "primary",
      ),
      p.configured && !p.live_feed
        ? button("Restart backend", () => void this.restart(), "secondary")
        : null,
      p.configured ? button("Disconnect", () => void this.disconnect(), "ghost") : null,
    );

    const k = c.claude;
    this.claude.status.textContent = k.installed ? "CLI found" : "CLI not found";
    this.claude.status.dataset.ok = String(k.installed);
    this.claude.detail.textContent = k.binary ?? "Install Claude Code, then log in.";
    replace(
      this.claude.actions,
      button("Log in to Claude", () => void this.terminal("claude-login"), "primary"),
    );
  }

  private async restart(): Promise<void> {
    this.note.textContent = "Restarting the backend";
    this.ctx.backend.set(await this.ctx.bridge.restartBackend());
    setTimeout(() => void this.recheck(), 4000);
  }

  private async disconnect(): Promise<void> {
    try {
      this.ctx.connections.set(await this.ctx.api.disconnectProjectX());
      this.note.textContent = "Disconnected. Restart the backend to drop the live feed.";
    } catch (err) {
      this.note.textContent = `Not changed: ${(err as Error).message}`;
    }
  }
}
