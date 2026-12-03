/**
 * Phase cues for hands-free: one short, quiet click when the voice loop changes phase
 * (listening, thinking, speaking), so you know where it is without looking. Synthesized
 * with Web Audio (no files): a few milliseconds of sine with a fast decay, pitched per
 * phase. A device that can vibrate also gets a short pulse; Macs cannot, so there it is
 * sound only.
 */

export type CuePhase = "listening" | "thinking" | "speaking" | "done";

const CUES: Record<CuePhase, { hz: number; ms: number; gain: number }> = {
  listening: { hz: 1320, ms: 45, gain: 0.07 },
  thinking: { hz: 660, ms: 35, gain: 0.05 },
  speaking: { hz: 990, ms: 30, gain: 0.05 },
  done: { hz: 880, ms: 60, gain: 0.06 },
};

let ctx: AudioContext | null = null;

export function cue(phase: CuePhase): void {
  const c = CUES[phase];
  try {
    ctx ??= new AudioContext();
    if (ctx.state === "suspended") void ctx.resume();
    const t = ctx.currentTime;
    const osc = ctx.createOscillator();
    const amp = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(c.hz, t);
    osc.frequency.exponentialRampToValueAtTime(c.hz * 0.8, t + c.ms / 1000);
    amp.gain.setValueAtTime(0, t);
    amp.gain.linearRampToValueAtTime(c.gain, t + 0.003);
    amp.gain.exponentialRampToValueAtTime(0.0001, t + c.ms / 1000);
    osc.connect(amp).connect(ctx.destination);
    osc.start(t);
    osc.stop(t + c.ms / 1000 + 0.01);
  } catch {
    /* audio unavailable: cues are optional */
  }
  if (typeof navigator.vibrate === "function") navigator.vibrate(phase === "done" ? [12, 40, 12] : 10);
}
