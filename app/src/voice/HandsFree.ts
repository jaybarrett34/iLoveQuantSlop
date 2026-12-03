/**
 * Hands-free mode: the chat panel swaps to a voice view (the VFJ mock-interview layout):
 * the glass orb, a status line, the last thing you said and the reply as it is spoken.
 *
 * Loop: listen (the mic stops itself after you pause) -> transcribe (Gemini) -> the same
 * desk assistant turn the chat runs (tools, grounded numbers) -> speak the reply (Gemini
 * TTS) while its text reveals in step with the audio -> listen again.
 *
 * Tickets: when a turn drafts one, the card takes the bottom of this view (the reply text
 * above it is trimmed to make room) and its levels are read back. Saying "confirm" then
 * approves exactly that ticket, the same as clicking Approve: the server re-runs the
 * guardrail before anything is sent. "Cancel" rejects it. The words are matched here,
 * in code, never by the model, and only a short utterance counts, so "don't confirm yet"
 * does nothing. If the ticket is dragged after the read-back it is read again first.
 */

import type { Ctx, PendingTicket } from "../app/context";
import { ticketSpeech } from "../chat/cards";
import { button, h } from "../lib/dom";
import { price, sideLabel } from "../lib/format";
import { Recorder, blobToB64, playPcm } from "./audio";
import type { Playback } from "./audio";
import { Orb } from "./Orb";
import { cue } from "./cues";

export interface VoiceTurn {
  /** Runs one assistant turn and resolves with the reply text. */
  send(text: string): Promise<string>;
}

const CONFIRM = /\b(confirm|confirmed|approve|approved|send it|send|place it|do it|go ahead|execute|yes|yeah|yep)\b/;
const CANCEL = /\b(cancel|reject|scrap|kill it|never mind|nevermind|no|nope)\b/;
const HOLD = ["not", "dont", "don", "wait", "hold", "later", "yet"];

/**
 * What an utterance means while a ticket is pending. Short phrases only (up to eight
 * words); any hedge ("don't", "wait", "not yet") means neither.
 */
export function ticketIntent(text: string): "confirm" | "cancel" | null {
  const words = text
    .toLowerCase()
    .replace(/[^a-z\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  if (!words.length || words.length > 8) return null;
  if (words.some((w) => HOLD.includes(w))) return null;
  const said = words.join(" ");
  const cancel = CANCEL.test(said);
  const confirm = CONFIRM.test(said);
  if (cancel === confirm) return null;
  return confirm ? "confirm" : "cancel";
}

/** Words of a phrase, lowercased, letters only. */
function wordsOf(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
}

/**
 * True when a transcript is mostly the assistant's own last reply picked up by the mic
 * (speaker echo): at least 60% of its words appear in what was just spoken.
 */
export function isEcho(heard: string, spoken: string): boolean {
  const h = wordsOf(heard);
  if (h.length < 3 || !spoken) return false;
  const said = new Set(wordsOf(spoken));
  return h.filter((w) => said.has(w)).length / h.length >= 0.6;
}

/** Quiet time after the reply ends before the mic opens, so the tail is not recorded. */
const ECHO_GUARD_MS = 450;

/** The first sentence of a refusal, for speaking (the card shows the full text). */
function short(message: string): string {
  if (/auto oco/i.test(message)) {
    return "TopstepX is on position brackets. Switch to Auto OCO brackets in its Risk Settings.";
  }
  const first = message.split(/(?<=\.)\s/)[0] ?? message;
  return first.length > 140 ? `${first.slice(0, 137)}...` : first;
}

type Phase = "listening" | "transcribing" | "thinking" | "speaking" | "paused";

const PHASE_TEXT: Record<Phase, string> = {
  listening: "Listening",
  transcribing: "Got it",
  thinking: "Thinking",
  speaking: "Speaking",
  paused: "Paused",
};

export class HandsFree {
  readonly el: HTMLElement;
  private readonly orb = new Orb();
  private readonly status: HTMLElement;
  private readonly you: HTMLElement;
  private readonly reply: HTMLElement;
  private readonly muteBtn: HTMLButtonElement;
  private readonly rec = new Recorder();
  private playback: Playback | null = null;
  private running = false;
  private muted = false;
  private phase: Phase = "paused";
  private offProgress: (() => void) | null = null;
  private offPending: (() => void) | null = null;
  private readonly ticketSlot: HTMLElement;
  /** The exact ticket object last read aloud; confirm only counts for that one. */
  private readBack: PendingTicket["ticket"] | null = null;
  /** Everything spoken in the last reply, to drop it if the mic hears it back. */
  private lastSpoken = "";

  constructor(
    private readonly ctx: Ctx,
    private readonly turn: VoiceTurn,
    private readonly onExit: () => void,
  ) {
    this.status = h("div", { class: "hf-status", role: "status", aria: { live: "polite" } });
    this.you = h("p", { class: "hf-you" });
    this.reply = h("p", { class: "hf-reply" });
    this.muteBtn = button("Mute", () => this.toggleMute(), "secondary");
    this.ticketSlot = h("div", { class: "hf-ticket", hidden: true, aria: { live: "polite" } });
    this.el = h(
      "section",
      { class: "hands-free", aria: { label: "Hands-free voice" }, hidden: true },
      h(
        "div",
        { class: "hf-head" },
        h("span", { class: "hf-live" }, h("span", { class: "hf-dot" }), "Hands-free"),
        h("span", { class: "spacer" }),
        h("span", { class: "muted hf-note", text: 'Say "confirm" to send a read-back ticket' }),
      ),
      h("div", { class: "hf-stage" }, this.orb.el),
      this.status,
      h("div", { class: "hf-captions" }, this.you, this.reply),
      this.ticketSlot,
      h(
        "div",
        { class: "hf-controls" },
        this.muteBtn,
        button("Exit hands-free", () => this.stop(), "ghost"),
      ),
    );
    // Tap the orb to cut the reply short and talk.
    this.orb.el.addEventListener("click", () => {
      if (this.phase === "speaking") this.playback?.stop();
    });
  }

  get active(): boolean {
    return this.running;
  }

  start(): void {
    if (this.running) return;
    this.running = true;
    this.muted = false;
    this.muteBtn.textContent = "Mute";
    this.el.hidden = false;
    this.you.textContent = "";
    this.reply.textContent =
      "Say what you want: read the chart, replay a strategy, draft an order.";
    this.offProgress = this.ctx.bus.on("chat-progress", (t) => {
      if (this.phase === "thinking") this.setPhase("thinking", t);
    });
    this.offPending = this.ctx.pending.subscribe((p) => this.renderTicket(p));
    this.orb.start();
    void this.loop();
  }

  /** The pending ticket, compact, in the space under the captions. */
  private renderTicket(p: PendingTicket | null): void {
    this.el.classList.toggle("has-ticket", !!p);
    this.ticketSlot.hidden = !p;
    if (!p) {
      this.ticketSlot.replaceChildren();
      this.readBack = null;
      return;
    }
    const t = p.ticket;
    this.ticketSlot.replaceChildren(
      h(
        "div",
        { class: "hf-ticket-head" },
        h("span", { class: "ticket-side", data: { side: t.side }, text: sideLabel(t.side) }),
        h("span", { class: "mono", text: `${t.qty} MNQ limit ${price(t.price)}` }),
      ),
      h("div", {
        class: "hf-ticket-levels mono",
        text: `SL ${price(t.stop_loss)}   TP ${price(t.take_profit)}`,
      }),
      h(
        "div",
        { class: "hf-ticket-actions" },
        button("Approve", () => void this.decide("confirm"), "primary"),
        button("Reject", () => void this.decide("cancel"), "secondary"),
        h("span", { class: "muted", text: 'or say "confirm" / "cancel"' }),
      ),
    );
  }

  /** Approve or reject the pending ticket, then say what happened. */
  private async decide(intent: "confirm" | "cancel"): Promise<void> {
    const p = this.ctx.pending.get();
    if (!p) return;
    if (intent === "cancel") {
      p.reject();
      await this.say("Cancelled.");
      return;
    }
    this.setPhase("thinking", "Sending");
    const res = await p.approve();
    if (!res) await this.say("It did not send. Check the ticket.");
    else if (res.accepted) {
      cue("done");
      await this.say(`Sent. ${sideLabel(p.ticket.side)} working at ${price(p.ticket.price)}.`);
    } else await this.say(`Not sent. ${short(res.message)} Fix it on the chart, or say cancel.`);
  }

  stop(): void {
    this.running = false;
    this.rec.stop();
    this.rec.close();
    this.playback?.stop();
    this.offProgress?.();
    this.offPending?.();
    this.offPending = null;
    this.orb.stop();
    this.el.hidden = true;
    this.onExit();
  }

  private toggleMute(): void {
    this.muted = !this.muted;
    this.muteBtn.textContent = this.muted ? "Unmute" : "Mute";
    if (this.muted) {
      this.rec.stop();
      this.setPhase("paused");
    } else if (this.phase === "paused") void this.loop();
  }

  private setPhase(p: Phase, detail?: string): void {
    if (p !== this.phase) {
      if (p === "listening" || p === "speaking") cue(p);
      else if (p === "thinking" && this.phase !== "transcribing") cue("thinking");
      else if (p === "transcribing") cue("thinking");
    }
    this.phase = p;
    this.status.textContent = detail ?? PHASE_TEXT[p];
    this.status.dataset.phase = p;
    if (p === "listening") this.orb.set("listening", () => this.rec.level());
    else if (p === "speaking") this.orb.set("speaking", () => this.playback?.level() ?? 0);
    else if (p === "paused") this.orb.set("idle");
    else this.orb.set("thinking");
  }

  private async loop(): Promise<void> {
    while (this.running && !this.muted) {
      try {
        this.setPhase("listening");
        const clip = await this.rec.record({ vad: true, silenceMs: 900, noSpeechMs: 15_000 });
        if (!this.running || this.muted) return;
        if (!clip.spoke || clip.blob.size < 2000) continue;
        this.setPhase("transcribing");
        const { text } = await this.ctx.api.transcribe(await blobToB64(clip.blob), clip.mime);
        if (!text.trim()) continue;
        if (isEcho(text, this.lastSpoken)) {
          this.ctx.journal("system", `Ignored echo of the assistant: "${text}"`);
          continue;
        }
        this.you.textContent = text;
        this.reply.textContent = "";
        const strat = this.ctx.pendingStrategy.get();
        const sIntent = strat ? ticketIntent(text) : null;
        if (strat) {
          this.ctx.journal("strategy", `Heard "${text}" -> ${sIntent ?? "not a confirm or cancel"}`);
        }
        if (strat && sIntent) {
          if (sIntent === "cancel") {
            strat.cancel();
            await this.say(`Discarded ${strat.name}.`);
          } else {
            this.setPhase("thinking", "Saving");
            const ok = await strat.confirm();
            if (ok) cue("done");
            await this.say(ok ? `Saved ${strat.name}.` : "Not saved. Check the window.");
          }
          continue;
        }
        const pending = this.ctx.pending.get();
        const intent = pending ? ticketIntent(text) : null;
        if (pending) {
          this.ctx.journal("order", `Heard "${text}" -> ${intent ?? "not a confirm or cancel"}`);
        }
        if (pending && intent) {
          if (intent === "confirm" && this.readBack !== pending.ticket) {
            await this.readTicket(pending);
            continue;
          }
          await this.decide(intent);
          continue;
        }
        this.lastSpoken = "";
        this.setPhase("thinking");
        const before = this.ctx.pending.get();
        const stratBefore = this.ctx.pendingStrategy.get();
        const answer = await this.turn.send(text);
        if (!this.running) return;
        await this.say(answer);
        const after = this.ctx.pending.get();
        if (after && after !== before) await this.readTicket(after);
        const proposed = this.ctx.pendingStrategy.get();
        if (proposed && proposed !== stratBefore) await this.say(`Strategy ${proposed.name} is open. Say confirm to save, or cancel.`);
      } catch (err) {
        this.setPhase("paused", `Voice error: ${(err as Error).message}`);
        this.muted = true;
        this.muteBtn.textContent = "Resume";
        return;
      }
    }
  }

  /** Read a ticket's levels aloud and ask for a spoken confirm. */
  private async readTicket(p: PendingTicket): Promise<void> {
    this.readBack = p.ticket;
    await this.say(`${ticketSpeech(p.ticket)} Say confirm to send, or cancel.`);
  }

  /** Speak ``text`` and reveal it at the pace of the audio. */
  private async say(text: string): Promise<void> {
    if (!text.trim()) return;
    this.lastSpoken = `${this.lastSpoken} ${text}`.slice(-2000);
    this.setPhase("thinking", "Finding the words");
    const speech = await this.ctx.api.speak(text);
    if (!this.running) return;
    this.playback = playPcm(speech.pcm_b64, speech.sample_rate);
    this.setPhase("speaking");
    const ms = Math.max(400, this.playback.seconds * 1000);
    const t0 = performance.now();
    const step = () => {
      if (this.phase !== "speaking") return;
      const f = Math.min(1, (performance.now() - t0) / ms);
      this.reply.textContent = text.slice(0, Math.ceil(text.length * f));
      if (f < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    await this.playback.done;
    this.reply.textContent = text;
    this.playback = null;
    await new Promise((r) => setTimeout(r, ECHO_GUARD_MS));
  }
}
