/**
 * Translucent take-profit and stop-loss boxes drawn behind the candles.
 *
 * Each zone spans from the entry bar to the exit bar (or the last bar while open):
 * a green box from entry to target and a red box from entry to stop.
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
}

class ZonesRenderer implements IPrimitivePaneRenderer {
  constructor(private readonly source: ZonesPrimitive) {}

  draw(): void {
    /* everything is drawn in drawBackground so candles stay on top */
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

class ZonesPaneView implements IPrimitivePaneView {
  private readonly r: ZonesRenderer;
  constructor(source: ZonesPrimitive) {
    this.r = new ZonesRenderer(source);
  }
  zOrder(): PrimitivePaneViewZOrder {
    return "bottom";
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
