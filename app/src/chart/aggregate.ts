/** Client-side bar aggregation so the 5m view works from the 1m stream. */

import type { Bar } from "../api/types";

export function bucketStart(iso: string, minutes: number): string {
  const ms = Date.parse(iso);
  const size = minutes * 60_000;
  return new Date(Math.floor(ms / size) * size).toISOString();
}

export function aggregate(bars: Bar[], minutes: number): Bar[] {
  if (minutes <= 1) return bars.slice();
  const out: Bar[] = [];
  for (const b of bars) {
    const ts = bucketStart(b.ts, minutes);
    const last = out.at(-1);
    if (last && last.ts === ts) {
      last.h = Math.max(last.h, b.h);
      last.l = Math.min(last.l, b.l);
      last.c = b.c;
      last.v = (last.v ?? 0) + (b.v ?? 0);
    } else {
      out.push({ ts, o: b.o, h: b.h, l: b.l, c: b.c, v: b.v ?? 0 });
    }
  }
  return out;
}

/**
 * Keeps a rolling 1m series and answers "what is the current bar at timeframe N".
 * Live updates arrive as 1m bars (new or revised); the view asks for the aggregated last bar.
 */
export class BarBook {
  private bars: Bar[] = [];

  constructor(private readonly cap = 3000) {}

  /** Replace history, keeping any live bars newer than its last bar. */
  load(bars: Bar[]): void {
    const tail = bars.at(-1);
    const end = tail ? Date.parse(tail.ts) : -Infinity;
    const newer = this.bars.filter((b) => Date.parse(b.ts) > end);
    this.bars = [...bars, ...newer].slice(-this.cap);
  }

  get size(): number {
    return this.bars.length;
  }

  push(bar: Bar): void {
    const last = this.bars.at(-1);
    if (last && last.ts === bar.ts) this.bars[this.bars.length - 1] = bar;
    else if (!last || Date.parse(bar.ts) > Date.parse(last.ts)) {
      this.bars.push(bar);
      if (this.bars.length > this.cap) this.bars.shift();
    }
  }

  all(minutes: number): Bar[] {
    return aggregate(this.bars, minutes);
  }

  /** The aggregated bar containing the latest 1m bar. */
  current(minutes: number): Bar | null {
    const last = this.bars.at(-1);
    if (!last) return null;
    const start = bucketStart(last.ts, minutes);
    const startMs = Date.parse(start);
    const members: Bar[] = [];
    for (let i = this.bars.length - 1; i >= 0; i--) {
      const b = this.bars[i];
      if (!b || Date.parse(b.ts) < startMs) break;
      members.unshift(b);
    }
    return aggregate(members, minutes)[0] ?? null;
  }

  get last(): Bar | null {
    return this.bars.at(-1) ?? null;
  }

  get first(): Bar | null {
    return this.bars[0] ?? null;
  }
}
