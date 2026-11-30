/**
 * Assistant panel (right side of the Desk), Copilot-like: model pill, settings gear,
 * message list with inline cards, two suggested prompts, a three-line composer, the
 * active strategy and the auto-approve switch. Implements BacktestSink so backtest
 * fills and summaries land in the conversation.
 */

import type { Ctx } from "../app/context";
import type {
  BacktestMode,
  BacktestStartPayload,
  BacktestStats,
  ChatMessage,
  ChatReply,
  ConfirmStrategyAction,
  Fill,
  MonteCarloSummary,
  Trade,
  UiAction,
} from "../api/types";
import { SettingsDialog } from "../components/dialogs";
import type { BacktestSink } from "../desk/BacktestPlayer";
import { Switch, button, h, iconButton, replace } from "../lib/dom";
import { FillsCard, TicketCard, card, errorText, signalCard, summaryCard } from "./cards";
import { ModelPicker } from "./ModelPicker";

const GEAR =
  "M9.3 1l.3 1.8c.4.1.8.3 1.1.5l1.5-1 1.6 1.6-1 1.5c.2.3.4.7.5 1.1l1.8.3v2.3l-1.8.3c-.1.4-.3.8-.5 1.1l1 1.5-1.6 1.6-1.5-1c-.3.2-.7.4-1.1.5L9.3 15H7l-.3-1.8c-.4-.1-.8-.3-1.1-.5l-1.5 1-1.6-1.6 1-1.5c-.2-.3-.4-.7-.5-1.1L1 9.2V6.9l1.8-.3c.1-.4.3-.8.5-1.1l-1-1.5 1.6-1.6 1.5 1c.3-.2.7-.4 1.1-.5L7 1h2.3zM8.2 5.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5z";

export class ChatPanel implements BacktestSink {
  readonly el: HTMLElement;
  private readonly log: HTMLElement;
  private readonly input: HTMLTextAreaElement;
  private readonly sendBtn: HTMLButtonElement;
  private readonly strategySelect: HTMLSelectElement;
  private readonly auto: Switch;
  private readonly settings: SettingsDialog;
  private readonly history: ChatMessage[] = [];
  private fills: FillsCard | null = null;
  private btStrategy = "";
  private busy = false;

  constructor(private readonly ctx: Ctx) {
    const picker = new ModelPicker(ctx);
    this.settings = new SettingsDialog(ctx);
    const gear = iconButton("Settings", GEAR, () => this.settings.show());

    this.log = h("div", {
      class: "chat-log",
      role: "log",
      aria: { label: "Conversation", live: "polite" },
    });
    this.input = h("textarea", {
      class: "input composer-input",
      attrs: {
        rows: 3,
        placeholder: "Ask about the chart, a strategy, or an order",
        spellcheck: "false",
      },
      aria: { label: "Message the assistant" },
    });
    this.input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        void this.send();
      }
    });
    this.sendBtn = button("Send", () => void this.send(), "primary", { class: "send-btn" });

    this.strategySelect = h("select", { class: "select", aria: { label: "Active strategy" } });
    this.strategySelect.addEventListener("change", () =>
      ctx.activeStrategy.set(this.strategySelect.value || null),
    );
    this.auto = new Switch("Auto-approve", (on) => void this.setAuto(on));
    ctx.desk.subscribe((s) => {
      if (s) this.auto.set(s.auto_approve);
    });

    const chips = h(
      "div",
      { class: "chips", aria: { label: "Suggested prompts" }, role: "group" },
      button("Replay a strategy", () => void this.send(this.prompt("replay")), "secondary", {
        class: "chip",
      }),
      button("Run Monte Carlo", () => void this.send(this.prompt("mc")), "secondary", {
        class: "chip",
      }),
    );

    this.el = h(
      "aside",
      { class: "chat-panel panel", data: { panel: "chat" }, aria: { label: "Assistant" } },
      h(
        "div",
        { class: "chat-head" },
        h("span", { class: "chat-title", text: "Assistant" }),
        picker.el,
        h("span", { class: "spacer" }),
        gear,
      ),
      this.log,
      h(
        "div",
        { class: "composer" },
        chips,
        h("div", { class: "composer-box" }, this.input, this.sendBtn),
        h(
          "div",
          { class: "composer-foot" },
          h(
            "label",
            { class: "strategy-pick" },
            h("span", { class: "muted", text: "Strategy" }),
            this.strategySelect,
          ),
          this.auto.el,
        ),
      ),
    );

    this.say(
      "assistant",
      "I read the MNQ chart, draft bracket limit orders for you to approve, and replay strategies on prior data or Monte Carlo sessions. Statistics come from code, not from me.",
    );
    ctx.whenUp(() => void this.loadStrategies());
    ctx.bus.on("strategies-changed", (name) => void this.loadStrategies(name));
    ctx.activeStrategy.subscribe((s) => {
      if (s && this.strategySelect.value !== s) this.strategySelect.value = s;
    });
  }

  // ── BacktestSink ──────────────────────────────────────────────────────────

  onStart(info: BacktestStartPayload): void {
    this.btStrategy = info.strategy;
    const what = info.mode === "monte_carlo" ? "Monte Carlo" : "Replay";
    this.fills = new FillsCard(`${what}: ${info.strategy}${info.date ? `, ${info.date}` : ""}`);
    this.append(this.fills.el);
  }

  onFill(fill: Fill): void {
    this.fills?.add(fill);
    this.scroll();
  }

  onSummary(mode: BacktestMode, s: BacktestStats | MonteCarloSummary, trades: Trade[]): void {
    this.append(summaryCard(mode, s, trades, this.btStrategy || "strategy"));
  }

  onError(message: string): void {
    this.say("assistant", `Backtest failed. ${message}`, "error");
  }

  // ── conversation ──────────────────────────────────────────────────────────

  private prompt(kind: "replay" | "mc"): string {
    const s = this.ctx.activeStrategy.get() ?? "trend_pullback";
    return kind === "replay" ? `Replay ${s} on prior data` : `Run Monte Carlo on ${s}`;
  }

  async send(text = this.input.value.trim()): Promise<void> {
    if (!text || this.busy) return;
    if (text === this.input.value.trim()) this.input.value = "";
    this.busy = true;
    this.sendBtn.disabled = true;
    this.say("user", text);
    const pending = h("div", { class: "msg msg-assistant msg-pending", text: "Working" });
    this.append(pending);
    try {
      const turn = await this.ctx.api.chat({
        text,
        model: this.ctx.model.get(),
        history: this.history.slice(-20),
      });
      this.history.push({ role: "user", content: text });
      this.renderTurn(turn);
    } catch (err) {
      this.say("assistant", `The assistant could not answer: ${(err as Error).message}`, "error");
    } finally {
      pending.remove();
      this.busy = false;
      this.sendBtn.disabled = false;
    }
  }

  private renderTurn(turn: ChatReply): void {
    for (const m of turn.messages) {
      if (m.role !== "assistant" || !m.content) continue;
      this.say("assistant", m.content);
      this.history.push(m);
    }
    if (turn.tool_calls.length) {
      const names = turn.tool_calls.map((t) => `${t.name}${t.ok ? "" : " (failed)"}`);
      this.append(h("div", { class: "tool-line quiet", text: `Tools: ${names.join(", ")}` }));
    }
    for (const a of turn.ui_actions) this.renderAction(a);
  }

  private renderAction(a: UiAction): void {
    switch (a.type) {
      case "signal":
        this.append(signalCard(a));
        break;
      case "ticket":
        this.append(new TicketCard(this.ctx, a).el);
        void this.ctx.refreshDesk();
        break;
      case "backtest":
        this.ctx.bus.emit("backtest", a);
        break;
      case "confirm_strategy":
        this.append(this.proposalCard(a));
        this.ctx.bus.emit("confirm-strategy", a);
        break;
      case "error":
        this.say("assistant", errorText(a.error_code, a.message), "error");
        break;
    }
  }

  private proposalCard(a: ConfirmStrategyAction): HTMLElement {
    const spec = a.spec;
    return card(
      "Proposed strategy",
      "Proposed strategy",
      h("div", { class: "card-title", text: spec.name }),
      h("p", { class: "card-body", text: spec.description }),
      h(
        "div",
        { class: "card-actions" },
        button("Review", () => this.ctx.bus.emit("confirm-strategy", a), "secondary"),
      ),
    );
  }

  private say(role: "user" | "assistant", text: string, tone: "normal" | "error" = "normal"): void {
    this.append(h("div", { class: `msg msg-${role}`, data: { tone }, text }));
  }

  private append(el: HTMLElement): void {
    this.log.appendChild(el);
    this.scroll();
  }

  private scroll(): void {
    this.log.scrollTop = this.log.scrollHeight;
  }

  private async setAuto(on: boolean): Promise<void> {
    try {
      const enabled = (await this.ctx.api.setAutoApprove(on)).auto_approve;
      this.auto.set(enabled);
      this.ctx.journal("system", `Auto-approve ${enabled ? "on" : "off"}`);
      await this.ctx.refreshDesk();
    } catch (err) {
      this.auto.set(!on);
      this.ctx.toast(`Auto-approve not changed: ${(err as Error).message}`, "error");
    }
  }

  private async loadStrategies(select?: string | null): Promise<void> {
    try {
      const list = await this.ctx.api.strategies();
      const preferred = list.find((s) => s.name === "trend_pullback") ?? list[0];
      const current = select ?? this.ctx.activeStrategy.get() ?? preferred?.name ?? null;
      replace(
        this.strategySelect,
        ...list.map((s) => h("option", { text: s.name, attrs: { value: s.name } })),
      );
      if (current) {
        this.strategySelect.value = current;
        this.ctx.activeStrategy.set(current);
      }
    } catch {
      /* the banner covers outages */
    }
  }
}
