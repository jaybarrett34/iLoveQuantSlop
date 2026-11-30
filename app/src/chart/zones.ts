/**
 * Translucent take-profit and stop-loss boxes drawn behind the candles.
 *
 * Each zone spans from the entry bar to the exit bar (or the last bar while open):
 * a green box from entry to target and a red box from entry to stop.
 *
 * Only the latest zone gets price labels (target, entry, stop). They sit just right of
 * its box on opaque chips above the candles, pushed apart vertically so they never
 * overlap each other, whatever the box height.
 */

import type {
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesPrimitive,
  PrimitivePaneViewZOrder,
  SeriesAttachedParameter,
  Time,
  UTCTimestamp,
} from "lightweight-charts";

type CanvasRenderingTarget2D = Parameters<IPrimitivePaneRenderer["draw"]>[0];

export interface TradeZone {
  id: string;
  entryTime: UTCTimestamp;
  exitTime: UTCTimestamp | null;
  entry: number;
  stop: number;
  target: number;
}

export interface ZoneColors {
  tp: string;
  sl: string;
  entry: string;
  /** Text colors for the target, entry and stop labels. */
  tpText: string;
  slText: string;
  entryText: string;
  /** Chip background (the panel color) and label font family. */
  chip: string;
  font: string;
}

export interface ZoneLabel {
  y: number;
  text: string;
  color: string;
}

/**
 * Spread labels so no two overlap: sorted by y, each at least `gap` below the one
 * above, then shifted back up as a block if that pushed the last past `maxY`.
 */
export function spreadLabels<T extends { y: number }>(labels: T[], gap: number, maxY: number): T[] {
  const out = [...labels].sort((a, b) => a.y - b.y).map((l) => ({ ...l }));
  for (let i = 1; i < out.length; i += 1) {
    const prev = out[i - 1] as T;
    const cur = out[i] as T;
    if (cur.y - prev.y < gap) cur.y = prev.y + gap;
  }
  const last = out.at(-1);
  const over = last ? last.y - maxY : 0;
  if (over > 0) for (const l of out) l.y -= over;
  for (let i = out.length - 2; i >= 0; i -= 1) {
    const next = out[i + 1] as T;
    const cur = out[i] as T;
    if (next.y - cur.y < gap) cur.y = next.y - gap;
  }
  return out;
}

const LABEL_PX = 11;
const PAD_X = 4;
const CHIP_H = LABEL_PX + 6;

class ZonesRenderer implements IPrimitivePaneRenderer {
  constructor(private readonly source: ZonesPrimitive) {}

  /** Price labels for the latest zone, on top of the candles. */
  draw(target: CanvasRenderingTarget2D): void {
    const p = this.source.params;
    const z = this.source.zones.at(-1);
    if (!p || !z) return;
    const ts = p.chart.timeScale();
    const series = p.series;
    const c = this.source.colors;
    const endT = z.exitTime ?? this.source.lastTime;
    const x2 = endT === null ? null : ts.timeToCoordinate(endT);
    const ys = [z.target, z.entry, z.stop].map((v) => series.priceToCoordinate(v));
    if (x2 === null || ys.some((y) => y === null)) return;
    const [yT, yE, yS] = ys as number[];
    const labels: ZoneLabel[] = [
      { y: yT as number, text: `TP ${fmt(z.target)}`, color: c.tpText },
      { y: yE as number, text: `Entry ${fmt(z.entry)}`, color: c.entryText },
      { y: yS as number, text: `SL ${fmt(z.stop)}`, color: c.slText },
    ];
    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      ctx.font = `${LABEL_PX}px ${c.font}`;
      ctx.textBaseline = "middle";
      const barW = Math.max(ts.options().barSpacing, 2);
      const widths = labels.map((l) => ctx.measureText(l.text).width + PAD_X * 2);
      const w = Math.max(...widths);
      // right of the box, or left of it when there is no room before the price axis
      let x = x2 + barW / 2 + 4;
      if (x + w > mediaSize.width - 2) {
        const x1 = ts.timeToCoordinate(z.entryTime) ?? x2;
        x = Math.max(2, x1 - barW / 2 - 4 - w);
      }
      const half = CHIP_H / 2;
      const placed = spreadLabels(labels, CHIP_H + 2, mediaSize.height - half - 2);
      for (const l of placed) {
        const top = Math.max(2, Math.round(l.y - half));
        ctx.fillStyle = c.chip;
        ctx.fillRect(x, top, w, CHIP_H);
        ctx.strokeStyle = l.color;
        ctx.lineWidth = 1;
        ctx.strokeRect(x + 0.5, top + 0.5, w - 1, CHIP_H - 1);
        ctx.fillStyle = l.color;
        ctx.fillText(l.text, x + PAD_X, top + half + 0.5);
      }
    });
  }

  drawBackground(target: CanvasRenderingTarget2D): void {
    const p = this.source.params;
    if (!p) return;
    const ts = p.chart.timeScale();
    const series = p.series;
    const zones = this.source.zones;
    const lastTime = this.source.lastTime;
    const colors = this.source.colors;
    target.useBitmapCoordinateSpace(
      ({ context: ctx, horizontalPixelRatio: hr, verticalPixelRatio: vr }) => {
        const barW = Math.max(ts.options().barSpacing, 2);
        for (const z of zones) {
          const x1 = ts.timeToCoordinate(z.entryTime);
          const endT = z.exitTime ?? lastTime;
          const x2 = endT === null ? null : ts.timeToCoordinate(endT);
          const yE = series.priceToCoordinate(z.entry);
          const yT = series.priceToCoordinate(z.target);
          const yS = series.priceToCoordinate(z.stop);
          if (x1 === null || x2 === null || yE === null || yT === null || yS === null) continue;
          const left = Math.round((x1 - barW / 2) * hr);
          const right = Math.round((x2 + barW / 2) * hr);
          const w = Math.max(right - left, 1);
          const box = (yA: number, yB: number, color: string) => {
            const top = Math.round(Math.min(yA, yB) * vr);
            const hgt = Math.max(Math.round(Math.abs(yA - yB) * vr), 1);
            ctx.fillStyle = color;
            ctx.fillRect(left, top, w, hgt);
          };
          box(yE, yT, colors.tp);
          box(yE, yS, colors.sl);
          ctx.fillStyle = colors.entry;
          ctx.fillRect(left, Math.round(yE * vr), w, Math.max(1, Math.round(vr)));
        }
      },
    );
  }
}

function fmt(v: number): string {
  return v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

class ZonesPaneView implements IPrimitivePaneView {
  private readonly r: ZonesRenderer;
  constructor(source: ZonesPrimitive) {
    this.r = new ZonesRenderer(source);
  }
  /** "normal": drawBackground still paints the boxes under the candles; draw() labels on top. */
  zOrder(): PrimitivePaneViewZOrder {
    return "normal";
  }
  renderer(): IPrimitivePaneRenderer {
    return this.r;
  }
}

export class ZonesPrimitive implements ISeriesPrimitive<Time> {
  params: SeriesAttachedParameter<Time> | null = null;
  zones: TradeZone[] = [];
  lastTime: UTCTimestamp | null = null;
  private readonly views: readonly IPrimitivePaneView[];

  constructor(readonly colors: ZoneColors) {
    this.views = [new ZonesPaneView(this)];
  }

  attached(param: SeriesAttachedParameter<Time>): void {
    this.params = param;
  }

  detached(): void {
    this.params = null;
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return this.views;
  }

  set(zones: TradeZone[], lastTime: UTCTimestamp | null): void {
    this.zones = zones;
    this.lastTime = lastTime;
    this.params?.requestUpdate();
  }
}
