/**
 * Hands-free mode: the chat panel swaps to a voice view (the VFJ mock-interview layout):
 * the glass orb, a status line, the last thing you said and the reply as it is spoken.
 *
 * Loop: listen (the mic stops itself after you pause) -> transcribe (Gemini) -> the same
 * desk assistant turn the chat runs (tools, grounded numbers) -> speak the reply (Gemini
 * TTS) while its text reveals in step with the audio -> listen again.
 *
 * Voice never approves an order. A drafted ticket lands in the chat as usual and waits
 * for a click (or for the auto-approve policy in practice mode).
 */

import type { Ctx } from "../app/context";
import { button, h } from "../lib/dom";
import { Recorder, blobToB64, playPcm } from "./audio";
import type { Playback } from "./audio";
import { Orb } from "./Orb";

export interface VoiceTurn {
  /** Runs one assistant turn and resolves with the reply text. */
  send(text: string): Promise<string>;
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

  constructor(
    private readonly ctx: Ctx,
    private readonly turn: VoiceTurn,
    private readonly onExit: () => void,
  ) {
    this.status = h("div", { class: "hf-status", role: "status", aria: { live: "polite" } });
    this.you = h("p", { class: "hf-you" });
    this.reply = h("p", { class: "hf-reply" });
    this.muteBtn = button("Mute", () => this.toggleMute(), "secondary");
    this.el = h(
      "section",
      { class: "hands-free", aria: { label: "Hands-free voice" }, hidden: true },
      h(
        "div",
        { class: "hf-head" },
        h("span", { class: "hf-live" }, h("span", { class: "hf-dot" }), "Hands-free"),
        h("span", { class: "spacer" }),
        h("span", { class: "muted hf-note", text: "Voice never approves orders" }),
      ),
      h("div", { class: "hf-stage" }, this.orb.el),
      this.status,
      h("div", { class: "hf-captions" }, this.you, this.reply),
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
    this.orb.start();
    void this.loop();
  }

  stop(): void {
    this.running = false;
    this.rec.stop();
    this.rec.close();
    this.playback?.stop();
    this.offProgress?.();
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
        this.you.textContent = text;
        this.reply.textContent = "";
        this.setPhase("thinking");
        const answer = await this.turn.send(text);
        if (!this.running) return;
        await this.say(answer);
      } catch (err) {
        this.setPhase("paused", `Voice error: ${(err as Error).message}`);
        this.muted = true;
        this.muteBtn.textContent = "Resume";
        return;
      }
    }
  }

  /** Speak ``text`` and reveal it at the pace of the audio. */
  private async say(text: string): Promise<void> {
    if (!text.trim()) return;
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
  }
}
