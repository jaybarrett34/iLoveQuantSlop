/**
 * Candlestick chart over TradingView Lightweight Charts v5.
 *
 * One instance per view (live, backtest). It owns candles, markers, trade zones and
 * working-order price lines. The TradingView attribution logo stays on (license).
 */

import {
  CandlestickSeries,
  LineSeries,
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
  LineData,
  MouseEventParams,
  ISeriesMarkersPluginApi,
  SeriesMarker,
  Time,
  UTCTimestamp,
} from "lightweight-charts";
import type { Bar } from "../api/types";
import { TICK, epochSec, price } from "../lib/format";
import { cssVar } from "../lib/theme";
import { EMA_COLORS, emaSeries } from "./indicators";
import type { TradeZone } from "./zones";
import { ZonesPrimitive } from "./zones";

export type ChartMarker = SeriesMarker<Time>;

export interface PriceLineSpec {
  price: number;
  title: string;
  kind: "entry" | "stop" | "target";
  /** Passed back to ``onLineDrag``; a line without one cannot be dragged. */
  id?: string;
  /** Draft levels are dashed and labeled so they read as not yet sent. */
  draft?: boolean;
}

/** Pixels from a line within which a press grabs it. */
const GRAB_PX = 6;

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
  private lineSpecs: PriceLineSpec[] = [];
  private deferredLines: PriceLineSpec[] | null = null;
  private dragging = false;
  private dragFn: ((id: string, price: number) => void) | null = null;
  private lastTime: UTCTimestamp | null = null;
  private count = 0;
  private bars: Bar[] = [];
  private emaLengths: number[] = [];
  private readonly emaSeries = new Map<number, ISeriesApi<"Line">>();
  private readonly legend: HTMLElement;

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
    this.legend = document.createElement("div");
    this.legend.className = "chart-legend mono";
    this.legend.setAttribute("aria-label", "Bar values");
    container.appendChild(this.legend);
    this.chart.subscribeCrosshairMove((p) => this.renderLegend(p));
    this.installLineDrag();
  }

  /** Called with a line's ``id`` and its new tick-rounded price when a drag ends. */
  onLineDrag(fn: (id: string, price: number) => void): void {
    this.dragFn = fn;
  }

  private lineNear(y: number): number {
    let best = -1;
    let bestD = GRAB_PX;
    this.lineSpecs.forEach((s, i) => {
      if (!s.id) return;
      const c = this.series.priceToCoordinate(s.price);
      if (c === null) return;
      const d = Math.abs(c - y);
      if (d <= bestD) {
        best = i;
        bestD = d;
      }
    });
    return best;
  }

  /**
   * TradingView-style line dragging. Presses within a few pixels of a draggable line
   * are caught in the capture phase so the chart does not pan; the line follows the
   * pointer and ``onLineDrag`` fires once on release.
   */
  private installLineDrag(): void {
    const el = this.container;
    const yOf = (e: MouseEvent): number => e.clientY - el.getBoundingClientRect().top;
    el.addEventListener("mousemove", (e) => {
      if (!this.dragging) el.style.cursor = this.lineNear(yOf(e)) >= 0 ? "ns-resize" : "";
    });
    el.addEventListener(
      "pointerdown",
      (e) => {
        if (this.lineNear(yOf(e)) >= 0) e.stopPropagation();
      },
      true,
    );
    el.addEventListener(
      "mousedown",
      (e) => {
        const i = this.lineNear(yOf(e));
        if (i < 0) return;
        e.stopPropagation();
        e.preventDefault();
        this.dragging = true;
        const move = (ev: MouseEvent): void => {
          const v = this.series.coordinateToPrice(yOf(ev));
          const spec = this.lineSpecs[i];
          if (v === null || !spec) return;
          const p = Math.round(Number(v) / TICK) * TICK;
          this.lineSpecs[i] = { ...spec, price: p };
          this.lines[i]?.applyOptions({ price: p });
        };
        const up = (): void => {
          window.removeEventListener("mousemove", move, true);
          window.removeEventListener("mouseup", up, true);
          this.dragging = false;
          const spec = this.lineSpecs[i];
          if (spec?.id) this.dragFn?.(spec.id, spec.price);
          if (this.deferredLines) {
            const next = this.deferredLines;
            this.deferredLines = null;
            this.setPriceLines(next);
          }
        };
        window.addEventListener("mousemove", move, true);
        window.addEventListener("mouseup", up, true);
      },
      true,
    );
  }

  /** Price under a click, rounded to the tick. Calls ``fn`` once per click on the plot. */
  onPriceClick(fn: (price: number) => void): void {
    this.chart.subscribeClick((p) => {
      if (!p.point) return;
      const v = this.series.coordinateToPrice(p.point.y);
      if (v === null) return;
      fn(Math.round(Number(v) / TICK) * TICK);
    });
  }

  /** Draw one EMA line per length (empty list removes them). */
  setEmas(lengths: number[]): void {
    this.emaLengths = [...new Set(lengths.filter((n) => n >= 1 && n <= 500))].slice(0, 6);
    for (const [n, s] of this.emaSeries) {
      if (!this.emaLengths.includes(n)) {
        this.chart.removeSeries(s);
        this.emaSeries.delete(n);
      }
    }
    this.emaLengths.forEach((n, i) => {
      if (this.emaSeries.has(n)) return;
      const s = this.chart.addSeries(LineSeries, {
        color: EMA_COLORS[i % EMA_COLORS.length],
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
        title: `EMA ${n}`,
      });
      this.emaSeries.set(n, s);
    });
    this.redrawEmas();
  }

  private redrawEmas(): void {
    for (const [n, s] of this.emaSeries) {
      const data: LineData<Time>[] = emaSeries(this.bars, n).map(({ i, v }) => ({
        time: epochSec(this.bars[i]!.ts) as UTCTimestamp,
        value: v,
      }));
      s.setData(data);
    }
  }

  private renderLegend(p: MouseEventParams<Time> | null): void {
    const c = p?.seriesData.get(this.series) as CandlestickData<Time> | undefined;
    const last = this.bars.at(-1);
    const o = c?.open ?? last?.o;
    const hi = c?.high ?? last?.h;
    const lo = c?.low ?? last?.l;
    const cl = c?.close ?? last?.c;
    if (o === undefined || hi === undefined || lo === undefined || cl === undefined) {
      this.legend.textContent = "";
      return;
    }
    const ch = cl - o;
    const emas = this.emaLengths
      .map((n) => {
        const v = p?.seriesData.get(this.emaSeries.get(n)!) as LineData<Time> | undefined;
        const val = v?.value ?? emaSeries(this.bars, n).at(-1)?.v;
        return val === undefined ? "" : `EMA${n} ${price(val)}`;
      })
      .filter(Boolean)
      .join("  ");
    this.legend.dataset.sign = ch >= 0 ? "up" : "down";
    this.legend.textContent = `O ${price(o)}  H ${price(hi)}  L ${price(lo)}  C ${price(cl)}  ${ch >= 0 ? "+" : ""}${ch.toFixed(2)}${emas ? `   ${emas}` : ""}`;
  }

  get barCount(): number {
    return this.count;
  }

  get zoneCount(): number {
    return this.zones.length;
  }

  setBars(bars: Bar[]): void {
    this.bars = [...bars];
    const data = bars.map(toCandle);
    this.series.setData(data);
    this.count = data.length;
    this.lastTime = (data.at(-1)?.time as UTCTimestamp | undefined) ?? null;
    this.redrawZones();
    this.redrawEmas();
    this.renderLegend(null);
    if (data.length) this.chart.timeScale().scrollToRealTime();
  }

  /** Append a new bar or update the last one (same timestamp). */
  pushBar(bar: Bar): void {
    const c = toCandle(bar);
    const t = c.time as UTCTimestamp;
    if (this.lastTime !== null && t < this.lastTime) return;
    if (this.lastTime === null || t > this.lastTime) {
      this.count += 1;
      this.bars.push(bar);
    } else {
      this.bars[this.bars.length - 1] = bar;
    }
    this.series.update(c);
    this.lastTime = t;
    this.redrawZones();
    if (this.emaSeries.size) this.redrawEmas();
    this.renderLegend(null);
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
    if (this.dragging) {
      this.deferredLines = specs;
      return;
    }
    this.lineSpecs = specs.map((s) => ({ ...s }));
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
        lineStyle: s.draft ? LineStyle.LargeDashed : s.kind === "entry" ? LineStyle.Solid : LineStyle.Dashed,
        lineWidth: s.id ? 2 : 1,
        axisLabelVisible: true,
        title: s.title,
      }),
    );
  }

  reset(): void {
    this.bars = [];
    this.redrawEmas();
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
