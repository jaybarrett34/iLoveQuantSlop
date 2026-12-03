/**
 * Microphone capture and PCM playback for voice.
 *
 * Recorder: one clip per call (MediaRecorder, opus in webm). With ``vad`` it stops by
 * itself after speech followed by a short silence, for hands-free turns. ``level()`` is
 * the current input loudness (0..1) for the orb.
 *
 * playPcm: 16-bit mono PCM from the server's TTS, with an output level for the orb.
 */

export interface RecorderOptions {
  /** Stop on its own after speech then ``silenceMs`` of quiet. */
  vad?: boolean;
  silenceMs?: number;
  maxMs?: number;
  /** Give up when nobody speaks for this long (hands-free re-arms). */
  noSpeechMs?: number;
}

export interface Clip {
  blob: Blob;
  mime: string;
  spoke: boolean;
}

const SPEECH_LEVEL = 0.06;

function rms(a: AnalyserNode, buf: Float32Array<ArrayBuffer>): number {
  a.getFloatTimeDomainData(buf);
  let s = 0;
  for (const v of buf) s += v * v;
  return Math.min(1, Math.sqrt(s / buf.length) * 4);
}

export class Recorder {
  private stream: MediaStream | null = null;
  private ctx: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private rec: MediaRecorder | null = null;
  private readonly buf = new Float32Array(1024);
  private stopFn: (() => void) | null = null;

  level(): number {
    return this.analyser ? rms(this.analyser, this.buf) : 0;
  }

  get recording(): boolean {
    return this.rec?.state === "recording";
  }

  /** Records until ``stop()`` (or VAD / max length). Resolves with the clip. */
  async record(opts: RecorderOptions = {}): Promise<Clip> {
    this.stream ??= await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    if (!this.ctx) {
      this.ctx = new AudioContext();
      this.analyser = this.ctx.createAnalyser();
      this.analyser.fftSize = 1024;
      this.ctx.createMediaStreamSource(this.stream).connect(this.analyser);
    }
    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";
    const rec = new MediaRecorder(this.stream, { mimeType: mime });
    this.rec = rec;
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    let spoke = false;
    const started = performance.now();
    let lastLoud = started;
    let timer = 0;
    const done = new Promise<Clip>((resolve) => {
      rec.onstop = () => {
        clearInterval(timer);
        resolve({ blob: new Blob(chunks, { type: mime }), mime, spoke });
      };
    });
    const stop = () => rec.state === "recording" && rec.stop();
    this.stopFn = stop;
    rec.start(250);
    timer = window.setInterval(() => {
      const now = performance.now();
      if (this.level() > SPEECH_LEVEL) {
        spoke = true;
        lastLoud = now;
      }
      if (now - started > (opts.maxMs ?? 60_000)) stop();
      if (!opts.vad) return;
      if (spoke && now - lastLoud > (opts.silenceMs ?? 900)) stop();
      if (!spoke && now - started > (opts.noSpeechMs ?? 12_000)) stop();
    }, 60);
    if (!opts.vad) spoke = true; // push-to-talk: always transcribe what was recorded
    return done;
  }

  stop(): void {
    this.stopFn?.();
  }

  /** Release the microphone. */
  close(): void {
    this.stop();
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    void this.ctx?.close();
    this.ctx = null;
    this.analyser = null;
  }
}

export function blobToB64(b: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",", 2)[1] ?? "");
    r.onerror = () => reject(r.error ?? new Error("could not read audio"));
    r.readAsDataURL(b);
  });
}

export interface Playback {
  done: Promise<void>;
  seconds: number;
  level(): number;
  stop(): void;
}

/** Plays base64 16-bit little-endian mono PCM (raw, or inside a WAV file). */
/**
 * The PCM samples inside a WAV file: walk the RIFF chunks and take exactly the ``data``
 * chunk's bytes, so trailing chunks (LIST and the like) are never played as noise.
 * Plain PCM (older TTS models) comes back unchanged.
 */
export function wavPcm(raw: string, fallbackRate: number): { pcm: string; rate: number } {
  if (!(raw.startsWith("RIFF") && raw.slice(8, 12) === "WAVE")) {
    return { pcm: raw, rate: fallbackRate };
  }
  const u32 = (i: number) =>
    (raw.charCodeAt(i) |
      (raw.charCodeAt(i + 1) << 8) |
      (raw.charCodeAt(i + 2) << 16) |
      (raw.charCodeAt(i + 3) << 24)) >>>
    0;
  let rate = fallbackRate;
  let at = 12;
  while (at + 8 <= raw.length) {
    const id = raw.slice(at, at + 4);
    const size = u32(at + 4);
    const body = at + 8;
    if (id === "fmt ") rate = u32(body + 4) || rate;
    if (id === "data") {
      // Streamed WAVs may carry a 0 or 0xFFFFFFFF size: then the data runs to the end.
      const end = size === 0 || size === 0xffffffff ? raw.length : Math.min(raw.length, body + size);
      return { pcm: raw.slice(body, end), rate };
    }
    at = body + size + (size & 1);
  }
  return { pcm: raw.slice(44), rate };
}

/** Milliseconds faded in and out so playback never starts or stops on a click. */
const FADE_MS = { in: 4, out: 25 };

export function playPcm(b64: string, sampleRate: number): Playback {
  const { pcm: raw, rate } = wavPcm(atob(b64), sampleRate);
  sampleRate = rate;
  const n = raw.length >> 1;
  const ctx = new AudioContext({ sampleRate });
  const buffer = ctx.createBuffer(1, Math.max(1, n), sampleRate);
  const ch = buffer.getChannelData(0);
  for (let i = 0; i < n; i++) {
    const v = raw.charCodeAt(2 * i) | (raw.charCodeAt(2 * i + 1) << 8);
    ch[i] = (v >= 0x8000 ? v - 0x10000 : v) / 0x8000;
  }
  const fadeIn = Math.min(n, Math.round((sampleRate * FADE_MS.in) / 1000));
  const fadeOut = Math.min(n, Math.round((sampleRate * FADE_MS.out) / 1000));
  for (let i = 0; i < fadeIn; i++) ch[i] = (ch[i] ?? 0) * (i / fadeIn);
  for (let i = 0; i < fadeOut; i++) ch[n - 1 - i] = (ch[n - 1 - i] ?? 0) * (i / fadeOut);
  const src = ctx.createBufferSource();
  src.buffer = buffer;
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 1024;
  src.connect(analyser).connect(ctx.destination);
  const buf = new Float32Array(1024);
  const done = new Promise<void>((resolve) => {
    src.onended = () => {
      void ctx.close();
      resolve();
    };
  });
  src.start();
  return {
    done,
    seconds: n / sampleRate,
    level: () => (ctx.state === "closed" ? 0 : rms(analyser, buf)),
    stop: () => {
      try {
        src.stop();
      } catch {
        /* already stopped */
      }
    },
  };
}
