/**
 * Candlestick chart over TradingView Lightweight Charts v5.
 *
 * One instance per view (live, backtest). It owns candles, markers, trade zones and
 * working-order price lines. The TradingView attribution logo stays on (license).
 */

import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  LineStyle,
  createChart,
  createSeriesMarkers,
} from "lightweight-charts";
import type {
  CandlestickData,
  IChartApi,
  IPriceLine,
  ISeriesApi,
  ISeriesMarkersPluginApi,
  SeriesMarker,
  Time,
  UTCTimestamp,
} from "lightweight-charts";
import type { Bar } from "../api/types";
import { epochSec } from "../lib/format";
import { cssVar } from "../lib/theme";
import type { TradeZone } from "./zones";
import { ZonesPrimitive } from "./zones";

export type ChartMarker = SeriesMarker<Time>;

export interface PriceLineSpec {
  price: number;
  title: string;
  kind: "entry" | "stop" | "target";
}

/** HH:MM in Central Time, the exchange clock, for axis ticks and the crosshair. */
function ctClock(sec: number): string {
  return new Date(sec * 1000).toLocaleTimeString("en-US", {
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Chicago",
  });
}

export function toCandle(b: Bar): CandlestickData<Time> {
  return { time: epochSec(b.ts) as UTCTimestamp, open: b.o, high: b.h, low: b.l, close: b.c };
}

export class PriceChart {
  readonly chart: IChartApi;
  private readonly series: ISeriesApi<"Candlestick">;
  private readonly markersApi: ISeriesMarkersPluginApi<Time>;
  private readonly zonesPrim: ZonesPrimitive;
  private markers: ChartMarker[] = [];
  private zones: TradeZone[] = [];
  private lines: IPriceLine[] = [];
  private lastTime: UTCTimestamp | null = null;
  private count = 0;

  constructor(readonly container: HTMLElement) {
    const text = cssVar("--color-text-muted");
    const grid = cssVar("--color-grid");
    this.chart = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: cssVar("--color-panel") },
        textColor: text,
        fontFamily: cssVar("--font-mono"),
        fontSize: 11,
        attributionLogo: true,
      },
      grid: { vertLines: { color: grid }, horzLines: { color: grid } },
      rightPriceScale: { borderColor: cssVar("--color-divider") },
      timeScale: {
        borderColor: cssVar("--color-divider"),
        timeVisible: true,
        secondsVisible: false,
        rightOffset: 6,
        // A narrower window keeps the same time span (trade boxes stay in view).
        lockVisibleTimeRangeOnResize: true,
        tickMarkFormatter: (t: Time) => (typeof t === "number" ? ctClock(t) : String(t)),
      },
      crosshair: { mode: CrosshairMode.Normal },
      localization: {
        timeFormatter: (t: Time) => (typeof t === "number" ? ctClock(t) : String(t)),
      },
    });
    const up = cssVar("--color-up");
    const down = cssVar("--color-down");
    this.series = this.chart.addSeries(CandlestickSeries, {
      upColor: up,
      downColor: down,
      borderUpColor: up,
      borderDownColor: down,
      wickUpColor: up,
      wickDownColor: down,
      priceFormat: { type: "price", precision: 2, minMove: 0.25 },
      // The header shows the last price; an axis label would cover a tick label.
      lastValueVisible: false,
    });
    this.markersApi = createSeriesMarkers(this.series, []);
    this.zonesPrim = new ZonesPrimitive({
      tp: cssVar("--color-tp-zone"),
      sl: cssVar("--color-sl-zone"),
      entry: cssVar("--color-text-muted"),
      tpText: cssVar("--color-tp"),
      slText: cssVar("--color-sl"),
      entryText: cssVar("--color-accent"),
      chip: cssVar("--color-panel"),
      font: cssVar("--font-mono"),
    });
    this.series.attachPrimitive(this.zonesPrim);
  }

  get barCount(): number {
    return this.count;
  }

  get zoneCount(): number {
    return this.zones.length;
  }

  setBars(bars: Bar[]): void {
    const data = bars.map(toCandle);
    this.series.setData(data);
    this.count = data.length;
    this.lastTime = (data.at(-1)?.time as UTCTimestamp | undefined) ?? null;
    this.redrawZones();
    if (data.length) this.chart.timeScale().scrollToRealTime();
  }

  /** Append a new bar or update the last one (same timestamp). */
  pushBar(bar: Bar): void {
    const c = toCandle(bar);
    const t = c.time as UTCTimestamp;
    if (this.lastTime !== null && t < this.lastTime) return;
    if (this.lastTime === null || t > this.lastTime) this.count += 1;
    this.series.update(c);
    this.lastTime = t;
    this.redrawZones();
  }

  setMarkers(markers: ChartMarker[]): void {
    this.markers = [...markers].sort((a, b) => Number(a.time) - Number(b.time));
    this.markersApi.setMarkers(this.markers);
  }

  addMarker(m: ChartMarker): void {
    this.setMarkers([...this.markers, m]);
  }

  setZones(zones: TradeZone[]): void {
    this.zones = zones;
    this.redrawZones();
  }

  upsertZone(zone: TradeZone): void {
    const rest = this.zones.filter((z) => z.id !== zone.id);
    this.setZones([...rest, zone]);
  }

  setPriceLines(specs: PriceLineSpec[]): void {
    for (const l of this.lines) this.series.removePriceLine(l);
    const colors = {
      entry: cssVar("--color-accent"),
      stop: cssVar("--color-sl"),
      target: cssVar("--color-tp"),
    };
    this.lines = specs.map((s) =>
      this.series.createPriceLine({
        price: s.price,
        color: colors[s.kind],
        lineWidth: 1,
        lineStyle: s.kind === "entry" ? LineStyle.Solid : LineStyle.Dashed,
        axisLabelVisible: true,
        title: s.title,
      }),
    );
  }

  reset(): void {
    this.series.setData([]);
    this.count = 0;
    this.setMarkers([]);
    this.setZones([]);
    this.setPriceLines([]);
    this.lastTime = null;
  }

  fit(): void {
    this.chart.timeScale().fitContent();
  }

  private redrawZones(): void {
    this.zonesPrim.set(this.zones, this.lastTime);
    this.container.dataset.bars = String(this.count);
    this.container.dataset.zones = String(this.zones.length);
  }
}
