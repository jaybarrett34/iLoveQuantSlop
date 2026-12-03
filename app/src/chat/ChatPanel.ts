/**
 * Assistant panel. The Desk gets the full panel (strategy pick, auto-approve, backtest
 * cards); Strategies, Results and Journal get a compact one scoped to that tab.
 *
 * Each turn goes over WS /ws/chat with the chart context (timeframe, EMAs) and the scope.
 * While it runs, the spinner shows the backend's progress (thinking, which tool). The
 * reply text is revealed progressively on arrival: the Claude CLI returns it whole, so
 * this is a client-side reveal, not token streaming. Messages typed while a turn runs
 * wait in a queue (removable) and go out in order.
 */

import type { Ctx } from "../app/context";
import type {
  BacktestMode,
  BacktestStartPayload,
  BacktestStats,
  ChatMessage,
  ChatProgress,
  ChatReply,
  ChatScope,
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
import { reveal, spinnerLogo } from "./motion";
import { Recorder, blobToB64 } from "../voice/audio";
import { HandsFree, ticketIntent } from "../voice/HandsFree";

const MIC =
  "M8 1.5a2.3 2.3 0 00-2.3 2.3v4.1a2.3 2.3 0 004.6 0V3.8A2.3 2.3 0 008 1.5zM3.9 7.4a.6.6 0 011.2 0 2.9 2.9 0 005.8 0 .6.6 0 011.2 0 4.1 4.1 0 01-3.5 4.05V13h1.6a.6.6 0 010 1.2H5.8a.6.6 0 010-1.2h1.6v-1.55A4.1 4.1 0 013.9 7.4z";
const WAVE =
  "M2 7h1.2v2H2zM4.4 5h1.2v6H4.4zM6.8 2.5H8v11H6.8zM9.2 4.5h1.2v7H9.2zM11.6 6h1.2v4h-1.2zM14 7.2h-1v1.6h1z";

const GEAR =
  "M9.3 1l.3 1.8c.4.1.8.3 1.1.5l1.5-1 1.6 1.6-1 1.5c.2.3.4.7.5 1.1l1.8.3v2.3l-1.8.3c-.1.4-.3.8-.5 1.1l1 1.5-1.6 1.6-1.5-1c-.3.2-.7.4-1.1.5L9.3 15H7l-.3-1.8c-.4-.1-.8-.3-1.1-.5l-1.5 1-1.6-1.6 1-1.5c-.2-.3-.4-.7-.5-1.1L1 9.2V6.9l1.8-.3c.1-.4.3-.8.5-1.1l-1-1.5 1.6-1.6 1.5 1c.3-.2.7-.4 1.1-.5L7 1h2.3zM8.2 5.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5z";

interface ScopeCopy {
  title: string;
  intro: string;
  placeholder: string;
  chips: [string, (c: ChatPanel) => string][];
}

/** Scopes with their own panel; "voice" is the desk panel spoken aloud. */
type PanelScope = Exclude<ChatScope, "voice">;

const SCOPES: Record<PanelScope, ScopeCopy> = {
  desk: {
    title: "Assistant",
    intro:
      "I read the MNQ chart, draft bracket limit orders for you to approve, and replay strategies on prior data or Monte Carlo sessions. Statistics come from code, not from me.",
    placeholder: "Ask about the chart, a strategy, or an order",
    chips: [
      ["Read the chart", () => "Read the last 30 bars and the EMAs. Any setup?"],
      ["Replay a strategy", (c) => `Replay ${c.strategy} on prior data`],
      ["Run Monte Carlo", (c) => `Run Monte Carlo on ${c.strategy}`],
    ],
  },
  strategies: {
    title: "Strategy assistant",
    intro: "I compare, explain and backtest the saved strategies. I draft no orders here.",
    placeholder: "Ask about a strategy or propose a new one",
    chips: [
      ["Compare strategies", () => "Compare the saved strategies in one line each."],
      ["Backtest selected", (c) => `Replay ${c.strategy} on prior data`],
    ],
  },
  results: {
    title: "Results assistant",
    intro: "I explain the saved results in plain words and suggest the next test.",
    placeholder: "Ask what a result means",
    chips: [["Explain the results", () => "Explain the saved results in plain words."]],
  },
  journal: {
    title: "Journal assistant",
    intro:
      "I review this session's orders, fills and desk events: what happened and what to repeat.",
    placeholder: "Ask about today's trades",
    chips: [["Review my session", () => "Review this session's fills and desk events."]],
  },
};

const STAGE_TEXT: Record<ChatProgress["stage"], (p: ChatProgress) => string> = {
  thinking: (p) => (p.step > 1 ? "Reading the results" : "Thinking"),
  tool_start: (p) => `Running ${(p.name ?? "tool").replaceAll("_", " ")}`,
  tool_done: (p) => `${(p.name ?? "tool").replaceAll("_", " ")} ${p.ok ? "done" : "failed"}`,
};

export interface ChatPanelOptions {
  scope?: PanelScope;
  compact?: boolean;
}

export class ChatPanel implements BacktestSink {
  readonly el: HTMLElement;
  readonly scope: PanelScope;
  private readonly log: HTMLElement;
  private readonly input: HTMLTextAreaElement;
  private readonly sendBtn: HTMLButtonElement;
  private readonly queueEl: HTMLElement;
  private readonly strategySelect: HTMLSelectElement;
  private readonly auto: Switch;
  private readonly settings: SettingsDialog;
  private readonly history: ChatMessage[] = [];
  private readonly queue: string[] = [];
  private fills: FillsCard | null = null;
  private btStrategy = "";
  private busy = false;
  private clearAfter: string | null = null;
  private readonly micBtn: HTMLButtonElement;
  private readonly hfBtn: HTMLButtonElement | null;
  private readonly dictation = new Recorder();
  private handsFree: HandsFree | null = null;

  constructor(
    private readonly ctx: Ctx,
    opts: ChatPanelOptions = {},
  ) {
    this.scope = opts.scope ?? "desk";
    const copy = SCOPES[this.scope];
    const compact = opts.compact ?? this.scope !== "desk";
    const picker = new ModelPicker(ctx);
    this.settings = new SettingsDialog(ctx);
    const gear = iconButton("Settings", GEAR, () => this.settings.show());
    const clear = button("Clear", () => this.clear(copy.intro), "ghost", {
      class: "chat-clear",
      aria: { label: "Clear chat" },
    });

    this.log = h("div", {
      class: "chat-log",
      role: "log",
      aria: { label: `${copy.title} conversation`, live: "polite" },
    });
    this.input = h("textarea", {
      class: "input composer-input",
      attrs: { rows: compact ? 2 : 3, placeholder: copy.placeholder, spellcheck: "false" },
      aria: { label: `Message the ${copy.title.toLowerCase()}` },
    });
    this.input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        this.submit();
      }
    });
    this.sendBtn = button("Send", () => this.submit(), "primary", { class: "send-btn" });
    this.micBtn = iconButton("Dictate", MIC, () => void this.dictate());
    this.micBtn.classList.add("mic-btn");
    this.micBtn.setAttribute("aria-pressed", "false");
    this.hfBtn = compact ? null : iconButton("Hands-free voice", WAVE, () => this.startHandsFree());
    this.hfBtn?.classList.add("hf-btn");
    this.queueEl = h("div", {
      class: "chat-queue",
      aria: { label: "Queued messages" },
      hidden: true,
    });

    this.strategySelect = h("select", { class: "select", aria: { label: "Active strategy" } });
    this.strategySelect.addEventListener("change", () =>
      ctx.activeStrategy.set(this.strategySelect.value || null),
    );
    this.auto = new Switch("Auto-approve", (on) => void this.setAuto(on));
    ctx.bus.on("strategies-changed", (name) => this.noteSaved(name));
    ctx.desk.subscribe((s) => {
      if (s) this.auto.set(s.auto_approve);
    });

    const chips = h(
      "div",
      { class: "chips", aria: { label: "Suggested prompts" }, role: "group" },
      ...copy.chips.map(([label, text]) =>
        button(label, () => this.submit(text(this)), "secondary", { class: "chip" }),
      ),
    );

    this.el = h(
      "aside",
      {
        class: `chat-panel panel ${compact ? "chat-compact" : ""}`.trim(),
        data: { panel: this.scope === "desk" ? "chat" : `chat-${this.scope}`, scope: this.scope },
        aria: { label: copy.title },
      },
      h(
        "div",
        { class: "chat-head" },
        h("span", { class: "chat-title", text: copy.title }),
        picker.el,
        h("span", { class: "spacer" }),
        clear,
        gear,
      ),
      this.log,
      h(
        "div",
        { class: "composer" },
        chips,
        this.queueEl,
        h(
          "div",
          { class: "composer-box" },
          this.input,
          h("div", { class: "composer-actions" }, this.micBtn, this.hfBtn, this.sendBtn),
        ),
        compact
          ? null
          : h(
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

    this.say("assistant", copy.intro);
    ctx.whenUp(() => void this.checkVoice());
    if (!compact) {
      ctx.whenUp(() => void this.loadStrategies());
      ctx.bus.on("strategies-changed", (name) => void this.loadStrategies(name));
      ctx.activeStrategy.subscribe((s) => {
        if (s && this.strategySelect.value !== s) this.strategySelect.value = s;
      });
    }
  }

  /**
   * Start a fresh conversation: empty the log, the model's history and the queue. An
   * unanswered ticket is dropped with its card (it was never sent); working orders and
   * positions at the broker are untouched.
   */
  clear(intro: string): void {
    if (this.busy) {
      // Finish the running reply first; send() clears once it is done.
      this.clearAfter = intro;
      this.queue.length = 0;
      this.renderQueue();
      return;
    }
    this.clearAfter = null;
    if (this.scope === "desk") this.ctx.pending.get()?.reject();
    this.history.length = 0;
    this.queue.length = 0;
    this.renderQueue();
    this.log.replaceChildren();
    this.say("assistant", intro);
  }

  /** Tell the model (through history) that the human saved a strategy, so it stops proposing it. */
  private noteSaved(name: string | null): void {
    if (!name) return;
    this.history.push({
      role: "user",
      content: `[app] I saved strategy ${name} in the confirm window. It is stored; do not propose it again.`,
    });
  }

  get strategy(): string {
    return this.ctx.activeStrategy.get() ?? "trend_pullback";
  }

  /** The composer, so voice dictation can write into it. */
  get composer(): HTMLTextAreaElement {
    return this.input;
  }

  // ── voice ─────────────────────────────────────────────────────────────────

  private async checkVoice(): Promise<void> {
    const ok = await this.ctx.api.voiceStatus().then(
      (v) => v.available,
      () => false,
    );
    const why = ok ? "" : " (add GEMINI_API_KEYS to .env, then restart the backend)";
    for (const b of [this.micBtn, this.hfBtn]) {
      if (!b) continue;
      b.disabled = !ok;
      b.title = `${b.getAttribute("aria-label") ?? ""}${why}`;
    }
  }

  /** Click to start talking, click again to stop; the words land in the composer. */
  private async dictate(): Promise<void> {
    if (this.dictation.recording) {
      this.dictation.stop();
      return;
    }
    this.micBtn.setAttribute("aria-pressed", "true");
    try {
      const clip = await this.dictation.record({ maxMs: 60_000 });
      this.micBtn.setAttribute("aria-pressed", "false");
      this.micBtn.dataset.busy = "true";
      const { text } = await this.ctx.api.transcribe(await blobToB64(clip.blob), clip.mime);
      if (text) {
        const cur = this.input.value.trim();
        this.input.value = cur ? `${cur} ${text}` : text;
        this.input.focus();
      }
    } catch (err) {
      this.ctx.toast(`Dictation failed: ${(err as Error).message}`, "error");
    } finally {
      this.micBtn.setAttribute("aria-pressed", "false");
      delete this.micBtn.dataset.busy;
      this.dictation.close();
    }
  }

  private startHandsFree(): void {
    if (!this.handsFree) {
      this.handsFree = new HandsFree(this.ctx, { send: (t) => this.send(t, "voice") }, () =>
        this.el.classList.remove("hf-on"),
      );
      this.el.appendChild(this.handsFree.el);
    }
    this.el.classList.add("hf-on");
    this.handsFree.start();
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

  /**
   * "confirm" / "cancel" typed or dictated while a ticket is pending: the same as its
   * Approve or Reject button (the server re-runs the guardrail). Matched in code; the
   * model never decides.
   */
  /** "confirm" / "cancel" while the strategy confirm window is open: Confirm or Discard. */
  private async decideStrategy(text: string): Promise<void> {
    const p = this.ctx.pendingStrategy.get();
    const intent = ticketIntent(text);
    if (!p || !intent) return;
    this.say("user", text);
    if (intent === "cancel") {
      p.cancel();
      this.say("assistant", `Discarded ${p.name}. Nothing was saved.`);
      return;
    }
    const ok = await p.confirm();
    this.say(
      "assistant",
      ok ? `Saved ${p.name}.` : `Not saved: see the confirm window.`,
      ok ? "normal" : "error",
    );
  }

  private async decideTicket(text: string): Promise<void> {
    const p = this.ctx.pending.get();
    const intent = ticketIntent(text);
    if (!p || !intent) return;
    this.say("user", text);
    this.ctx.journal("order", `Chat "${text}" -> ${intent} ${p.ticket.client_id}`);
    if (intent === "cancel") {
      p.reject();
      this.say("assistant", "Ticket rejected. Nothing was sent.");
      return;
    }
    const res = await p.approve();
    if (!res) this.say("assistant", "It did not send. See the ticket.", "error");
    else if (res.accepted) this.say("assistant", `Sent: ${res.message}.`);
    else this.say("assistant", `Not sent: ${res.message}`, "error");
  }

  /** Send now, or queue behind the running turn. */
  submit(text = this.input.value.trim()): void {
    if (!text) return;
    if (text === this.input.value.trim()) this.input.value = "";
    if (this.ctx.pendingStrategy.get() && ticketIntent(text)) {
      void this.decideStrategy(text);
      return;
    }
    if (this.scope === "desk" && this.ctx.pending.get() && ticketIntent(text)) {
      void this.decideTicket(text);
      return;
    }
    if (this.busy) {
      this.queue.push(text);
      this.renderQueue();
      return;
    }
    void this.send(text);
  }

  private renderQueue(): void {
    this.queueEl.hidden = this.queue.length === 0;
    replace(
      this.queueEl,
      ...this.queue.map((q, i) =>
        h(
          "div",
          { class: "queued" },
          h("span", { class: "queued-label muted", text: i === 0 ? "Next" : `+${i}` }),
          h("span", { class: "queued-text", text: q }),
          button(
            "×",
            () => {
              this.queue.splice(i, 1);
              this.renderQueue();
            },
            "ghost",
            { class: "queued-x", aria: { label: "Remove queued message" } },
          ),
        ),
      ),
    );
  }

  /** One turn. Resolves with the assistant's reply text (for hands-free voice). */
  async send(text: string, scope: ChatScope = this.scope): Promise<string> {
    this.busy = true;
    this.say("user", text);
    const status = h("span", { class: "pending-text", text: "Thinking" });
    const pending = h(
      "div",
      { class: "msg msg-assistant msg-pending", role: "status" },
      spinnerLogo(),
      status,
    );
    this.append(pending);
    let reply: string;
    try {
      const turn = await this.ctx.api.chatStream(
        {
          text,
          model: this.ctx.model.get(),
          history: this.history.slice(-20),
          scope,
          strategy: this.ctx.activeStrategy.get(),
          chart: this.ctx.chart.get(),
        },
        (p) => {
          status.textContent = STAGE_TEXT[p.stage](p);
          this.ctx.bus.emit("chat-progress", status.textContent);
        },
      );
      pending.remove();
      this.history.push({ role: "user", content: text });
      reply = await this.renderTurn(turn);
    } catch (err) {
      pending.remove();
      reply = `The assistant could not answer: ${(err as Error).message}`;
      this.say("assistant", reply, "error");
    } finally {
      this.busy = false;
      if (this.clearAfter !== null) this.clear(this.clearAfter);
      const next = this.queue.shift();
      this.renderQueue();
      if (next) void this.send(next);
    }
    return reply;
  }

  private async renderTurn(turn: ChatReply): Promise<string> {
    if (turn.tool_calls.length) {
      const names = turn.tool_calls.map((t) => `${t.name}${t.ok ? "" : " (failed)"}`);
      this.append(h("div", { class: "tool-line quiet", text: `Tools: ${names.join(", ")}` }));
    }
    const said: string[] = [];
    const reveals: Promise<void>[] = [];
    for (const m of turn.messages) {
      if (m.role !== "assistant" || !m.content) continue;
      const el = this.say("assistant", "");
      reveals.push(reveal(el, m.content, () => this.scroll()));
      this.history.push(m);
      said.push(m.content);
    }
    // Cards (tickets especially) render at once: a limit drafted at the last price must
    // not wait for the text animation while the market moves.
    for (const a of turn.ui_actions) this.renderAction(a);
    await Promise.all(reveals);
    return said.join("\n\n");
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

  private say(
    role: "user" | "assistant",
    text: string,
    tone: "normal" | "error" = "normal",
  ): HTMLElement {
    const el = h("div", { class: `msg msg-${role}`, data: { tone }, text });
    this.append(el);
    return el;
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
