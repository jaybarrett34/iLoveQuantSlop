/**
 * The hands-free orb: a WebGL liquid-glass sphere (shader in strands.glsl.ts), ported from
 * the VFJ mock interview's Strands component without React.
 *
 * States, with the VFJ palettes:
 *   listening  warm reds and ambers, moving with the microphone level
 *   thinking   lime and cyan, brighter, a steady churn while the assistant works
 *   speaking   violet and blue, moving with the voice's output level
 * Falls back to a CSS glass ball when WebGL2 is not available.
 */

import { FRAG, VERT } from "./strands.glsl";

export type OrbState = "idle" | "listening" | "thinking" | "speaking";

const PALETTES: Record<OrbState, string[]> = {
  idle: ["#d95b56", "#ba5046", "#ffa24c", "#ffe0b3", "#f43f5e", "#f43f5e", "#f97316"],
  listening: ["#d95b56", "#ba5046", "#ffa24c", "#ffe0b3", "#f43f5e", "#f43f5e", "#f97316"],
  thinking: ["#84cc16", "#eab308", "#84cc16", "#84cc16", "#06b6d4", "#84cc16", "#84cc16"],
  speaking: ["#a855f7", "#3b82f6", "#3b82f6", "#6366f1", "#6366f1", "#a855f7", "#7c3aed"],
};

interface Look {
  energy: number;
  intensity: number;
  speed: number;
  amplitude: number;
  spread: number;
  glow: number;
  hueShift: number;
  rim: number;
  thickness: number;
}

const LOOKS: Record<OrbState, Look> = {
  idle: {
    energy: 0.3,
    intensity: 0.4,
    speed: 0.6,
    amplitude: 1,
    spread: 0.4,
    glow: 0.6,
    hueShift: 0,
    rim: 1,
    thickness: 1,
  },
  listening: {
    energy: 0.6,
    intensity: 0.5,
    speed: 1,
    amplitude: 1,
    spread: 0.4,
    glow: 0.6,
    hueShift: 0,
    rim: 1,
    thickness: 1,
  },
  thinking: {
    energy: 0.6,
    intensity: 1.5,
    speed: 1.4,
    amplitude: 1,
    spread: 0.4,
    glow: 0.6,
    hueShift: 0,
    rim: 1,
    thickness: 1,
  },
  speaking: {
    energy: 0.6,
    intensity: 1.5,
    speed: 2.5,
    amplitude: 1.55,
    spread: 1.55,
    glow: 1.1,
    hueShift: 0.23,
    rim: 1.2,
    thickness: 0.6,
  },
};

const ROLES = 7;
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

function hexToRgb(hex: string): [number, number, number] {
  const v = parseInt(hex.replace("#", "").slice(0, 6), 16);
  return [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255];
}

function palette(colors: string[]): Float32Array {
  const rgb = colors.map(hexToRgb);
  const flat = new Float32Array(8 * 3);
  for (let i = 0; i < ROLES; i++) {
    const t = rgb.length > 1 ? (i / (ROLES - 1)) * (rgb.length - 1) : 0;
    const a = Math.floor(t);
    const b = Math.min(a + 1, rgb.length - 1);
    const f = t - a;
    flat.set(
      rgb[a]!.map((c, k) => c + (rgb[b]![k]! - c) * f),
      i * 3,
    );
  }
  return flat;
}

/** A fake syllable envelope, used only when no real level is given. */
function speechEnvelope(t: number): number {
  const s = (a: number, b: number, x: number) => {
    const k = clamp((x - a) / (b - a), 0, 1);
    return k * k * (3 - 2 * k);
  };
  const phrase = s(-0.8, -0.3, 0.6 * Math.sin(t * 2.7) + 0.5 * Math.sin(t * 1.53 + 1.2));
  const syllable = Math.max(0, Math.sin(t * 17 + 1.6 * Math.sin(t * 5.3)));
  return phrase * (0.35 + 0.65 * syllable) * (0.85 + 0.4 * Math.sin(t * 3.7 + 0.7));
}

const UNIFORMS = [
  "uResolution",
  "uMotion",
  "uLevel",
  "uColors",
  "uCount",
  "uAmplitude",
  "uWaviness",
  "uThickness",
  "uGlow",
  "uTaper",
  "uSpread",
  "uHueShift",
  "uIntensity",
  "uSaturation",
  "uScale",
  "uGlass",
  "uRadius",
  "uRefraction",
  "uDispersion",
  "uRim",
  "uLean",
  "uIntro",
  "uPulse",
  "uLight",
  "uOpacity",
] as const;

export class Orb {
  readonly el: HTMLElement;
  private readonly canvas: HTMLCanvasElement;
  private readonly gl: WebGL2RenderingContext | null;
  private loc: Partial<Record<(typeof UNIFORMS)[number], WebGLUniformLocation | null>> = {};
  private state: OrbState = "idle";
  private look: Look = { ...LOOKS.idle };
  private colors = palette(PALETTES.idle);
  private levelFn: (() => number) | null = null;
  private raf = 0;
  private last = 0;
  private clock = 0;
  private pace = 0;
  private activity = 0;
  private intro = 0;
  private pulse = 0;
  private pulseV = 0;
  private speechT = 0;
  private readonly reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)");
  private readonly resizeObs: ResizeObserver;

  constructor() {
    this.el = document.createElement("div");
    this.el.className = "orb";
    this.el.setAttribute("aria-hidden", "true");
    this.canvas = document.createElement("canvas");
    this.el.appendChild(this.canvas);
    this.gl = this.canvas.getContext("webgl2", {
      alpha: true,
      premultipliedAlpha: true,
      antialias: false,
    });
    if (!this.gl || !this.setup()) {
      this.el.classList.add("orb-fallback");
    }
    this.el.addEventListener("pointerdown", () => {
      this.pulseV += 5;
    });
    this.resizeObs = new ResizeObserver(() => this.resize());
    this.resizeObs.observe(this.el);
  }

  /** Switch look and palette; ``level`` supplies 0..1 loudness (mic or voice). */
  set(state: OrbState, level: (() => number) | null = null): void {
    this.state = state;
    this.levelFn = level;
    this.colors = palette(PALETTES[state]);
    this.el.dataset.state = state;
    this.pulseV += state === "speaking" ? 3 : 1.5;
    this.start();
  }

  start(): void {
    if (!this.raf && this.gl) this.raf = requestAnimationFrame((t) => this.frame(t));
  }

  stop(): void {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    this.last = 0;
  }

  destroy(): void {
    this.stop();
    this.resizeObs.disconnect();
    this.gl?.getExtension("WEBGL_lose_context")?.loseContext();
  }

  private setup(): boolean {
    const gl = this.gl!;
    const sh = (type: number, src: string) => {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src);
      gl.compileShader(s);
      return s;
    };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, VERT));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FRAG));
    gl.bindAttribLocation(p, 0, "position");
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return false;
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.useProgram(p);
    for (const n of UNIFORMS) this.loc[n] = gl.getUniformLocation(p, n);
    gl.disable(gl.BLEND);
    gl.clearColor(0, 0, 0, 0);
    return true;
  }

  private resize(): void {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(this.el.clientWidth * dpr));
    const h = Math.max(1, Math.round(this.el.clientHeight * dpr));
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
  }

  private frame(now: number): void {
    this.raf = 0;
    const gl = this.gl;
    if (!gl) return;
    const dt = this.last ? clamp((now - this.last) / 1000, 0, 0.05) : 0;
    this.last = now;
    const reduced = !!this.reduced?.matches;
    // ease the look toward the state's target values
    const target = LOOKS[this.state];
    const ease = 1 - Math.exp(-dt / 0.35);
    for (const k of Object.keys(target) as (keyof Look)[]) {
      this.look[k] += (target[k] - this.look[k]) * ease;
    }
    this.intro = reduced ? 1 : Math.min(1, this.intro + dt / 1.4);
    this.pulseV += (-170 * this.pulse - 14 * this.pulseV) * dt;
    this.pulse += this.pulseV * dt;
    this.speechT += dt;
    const real = this.levelFn?.();
    const voice =
      real !== undefined
        ? clamp(real * 1.6, 0, 1)
        : this.state === "thinking" && !reduced
          ? 0.35 + 0.25 * speechEnvelope(this.speechT * 0.5)
          : 0;
    const want = Math.min(1.2, Math.max(this.look.energy, voice));
    this.activity +=
      (want - this.activity) * (1 - Math.exp(-dt / (want > this.activity ? 0.12 : 0.4)));
    this.pace += (Math.min(1, this.activity) - this.pace) * (1 - Math.exp(-dt / 0.8));
    if (!reduced) this.clock += dt * this.look.speed * (0.6 + 1.6 * this.pace);
    this.draw(gl);
    this.raf = requestAnimationFrame((t) => this.frame(t));
  }

  private draw(gl: WebGL2RenderingContext): void {
    const L = this.loc;
    const c = this.clock;
    const sway = 0.75 + 0.45 * this.pace;
    const look = this.look;
    const light = document.documentElement.dataset.theme === "light" ? 1 : 0;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.uniform2f(L.uResolution!, this.canvas.width, this.canvas.height);
    gl.uniform3f(
      L.uMotion!,
      (0.26 * Math.sin(0.53 * c) + 0.1 * Math.sin(1.19 * c + 1.3)) * sway,
      1 + (0.06 * Math.sin(0.71 * c) + 0.035 * Math.sin(1.37 * c + 0.4)) * sway,
      0.06 * Math.sin(0.41 * c + 2) * sway,
    );
    gl.uniform1f(L.uLevel!, clamp(this.activity, 0, 1));
    gl.uniform3fv(L.uColors!, this.colors);
    gl.uniform1i(L.uCount!, 3);
    gl.uniform1f(L.uAmplitude!, look.amplitude);
    gl.uniform1f(L.uWaviness!, 0.4);
    gl.uniform1f(L.uThickness!, look.thickness);
    gl.uniform1f(L.uGlow!, look.glow);
    gl.uniform1f(L.uTaper!, 1);
    gl.uniform1f(L.uSpread!, look.spread);
    gl.uniform1f(L.uHueShift!, look.hueShift);
    gl.uniform1f(L.uIntensity!, look.intensity);
    gl.uniform1f(L.uSaturation!, 1);
    gl.uniform1f(L.uScale!, 1);
    gl.uniform1f(L.uGlass!, 1);
    gl.uniform1f(L.uRadius!, 0.42);
    gl.uniform1f(L.uRefraction!, 1);
    gl.uniform1f(L.uDispersion!, 1);
    gl.uniform1f(L.uRim!, look.rim);
    gl.uniform2f(L.uLean!, 0, 0);
    gl.uniform1f(L.uIntro!, 1 - Math.pow(1 - this.intro, 3));
    gl.uniform1f(L.uPulse!, this.pulse);
    gl.uniform1f(L.uLight!, light);
    gl.uniform1f(L.uOpacity!, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
