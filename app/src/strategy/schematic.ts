/** A StrategySpec explained in plain words, plus a small entry/stop/target diagram. */

import type { StrategySpec } from "../api/types";
import { h } from "../lib/dom";
import { plural } from "../lib/format";

const WORDS: Record<string, string> = {
  close: "close",
  open: "open",
  high: "high",
  low: "low",
  volume: "volume",
  ret1: "1-bar return",
  ret5: "5-bar return",
  ema20: "EMA 20",
  ema50: "EMA 50",
  ema100: "EMA 100",
  atr14: "ATR 14",
  vwap: "VWAP",
  rsi14: "RSI 14",
  prior_high: "prior day high",
  prior_low: "prior day low",
  prior_close: "prior day close",
  daily_sma20: "20-day average",
  rth_open: "RTH open",
  range_pos: "position in the day's range",
  or_high: "opening range high",
  or_low: "opening range low",
  minute_of_day: "time of day",
};

/** Comparison words for a time of day: `minute_of_day >= 600` reads "from 10:00 CT". */
const TIME_WORDS: Record<string, string> = {
  ">=": "from",
  ">": "after",
  "<=": "until",
  "<": "before",
  "==": "at",
};

/** The same comparison read from the other side: `600 <= minute_of_day` is `minute_of_day >= 600`. */
const FLIP: Record<string, string> = { ">=": "<=", "<=": ">=", ">": "<", "<": ">", "==": "==" };

const OPS: [RegExp, string][] = [
  [/>=/g, " at or above "],
  [/<=/g, " at or below "],
  [/==/g, " equals "],
  [/!=/g, " differs from "],
  [/>/g, " above "],
  [/</g, " below "],
  [/\*/g, " times "],
  [/\//g, " divided by "],
  [/\+/g, " plus "],
  [/(^|[\s(,])-(?=\s*[\w(])/g, "$1 minus "],
  [/(\w)\s*-\s*/g, "$1 minus "],
];

const FUNCS: Record<string, string> = {
  prev: "previous",
  abs: "size of",
  min: "lower of",
  max: "higher of",
};

/** Minutes after midnight CT as "HH:MM CT". */
export function clockCT(minutes: number): string {
  const hh = String(Math.floor(minutes / 60)).padStart(2, "0");
  const mm = String(Math.round(minutes % 60)).padStart(2, "0");
  return `${hh}:${mm} CT`;
}

/** Turn an expression like `close > ema20 and minute_of_day >= 600` into plain words. */
export function exprWords(expr: string): string {
  let s = expr
    .replace(
      /\bminute_of_day\s*(>=|<=|==|>|<)\s*(\d+(?:\.\d+)?)/g,
      (_m, op: string, n: string) => `${TIME_WORDS[op]} ${clockCT(Number(n))}`,
    )
    .replace(
      /(\d+(?:\.\d+)?)\s*(>=|<=|==|>|<)\s*minute_of_day\b/g,
      (_m, n: string, op: string) => `${TIME_WORDS[FLIP[op] ?? op]} ${clockCT(Number(n))}`,
    );
  // Innermost function calls first, so nesting like prev(abs(x)) unwinds.
  for (let i = 0; i < 5; i += 1) {
    const next = s.replace(
      /\b(prev|abs|min|max)\(([^()]*)\)/g,
      (_m, f: string, args: string) =>
        `${FUNCS[f]} ${args
          .split(",")
          .map((a) => a.trim())
          .join(" and ")}`,
    );
    if (next === s) break;
    s = next;
  }
  for (const [re, word] of OPS) s = s.replace(re, word);
  return s
    .replace(/\b[a-z_][a-z0-9_]*\b/gi, (w) => WORDS[w] ?? w)
    .replace(/\s+/g, " ")
    .trim();
}

export interface PlainStrategy {
  entry: string;
  stop: string;
  target: string;
  filters: string;
  session: string;
}

export function describe(spec: StrategySpec): PlainStrategy {
  const side = spec.entry.side ?? "buy";
  const order = spec.entry.order ?? "limit";
  const ex = spec.exit ?? {};
  let stop = "1.5 x ATR 14 from entry";
  if (ex.stop_ticks) stop = `${plural(ex.stop_ticks, "tick")} from entry`;
  else if (ex.stop_atr_mult) stop = `${ex.stop_atr_mult} x ATR 14 from entry`;
  if (ex.stop_clamp_ticks)
    stop += `, kept between ${ex.stop_clamp_ticks[0]} and ${ex.stop_clamp_ticks[1]} ticks`;
  const filters = spec.filters?.length ? spec.filters.map(exprWords).join("; ") : "none";
  return {
    entry: `${side === "buy" ? "Buy" : "Sell"} ${spec.qty ?? 1} with a ${order} at ${exprWords(spec.entry.price ?? "close")} when ${exprWords(spec.entry.when)}, on ${spec.bar_minutes ?? 5}m bars`,
    stop,
    target: `${ex.target_r ?? 2} R (${ex.target_r ?? 2} times the stop distance)`,
    filters,
    session: `${(spec.conditions?.session ?? "rth").toUpperCase()} only, flat by ${ex.flat_by_ct ?? "14:45"} CT, at most ${plural(spec.max_trades_per_day ?? 3, "trade")} a day`,
  };
}

/** Inline SVG: entry line with a target box on the profit side and a stop box on the loss side. */
export function diagram(spec: StrategySpec): SVGSVGElement {
  const ns = "http://www.w3.org/2000/svg";
  const buy = (spec.entry.side ?? "buy") === "buy";
  const r = spec.exit?.target_r ?? 2;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 260 120");
  svg.setAttribute("class", "schematic-svg");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Entry, stop and target diagram");
  const unit = 70 / (r + 1);
  const entryY = buy ? 10 + unit * r : 10 + unit;
  const add = (tag: string, attrs: Record<string, string | number>, text?: string) => {
    const el = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
    if (text) el.textContent = text;
    svg.appendChild(el);
  };
  const tpTop = buy ? 10 : entryY;
  const slTop = buy ? entryY : 10;
  add("rect", { x: 40, y: tpTop, width: 150, height: unit * r, class: "sch-tp" });
  add("rect", { x: 40, y: slTop, width: 150, height: unit, class: "sch-sl" });
  add("line", { x1: 30, x2: 200, y1: entryY, y2: entryY, class: "sch-entry" });
  const tpMid = tpTop + (unit * r) / 2 + 3;
  const slMid = slTop + unit / 2 + 3;
  add("text", { x: 206, y: tpMid, class: "sch-label" }, `Target ${r}R`);
  add("text", { x: 206, y: entryY + 3, class: "sch-label" }, "Entry");
  add("text", { x: 206, y: slMid, class: "sch-label" }, "Stop 1R");
  add("text", { x: 40, y: 110, class: "sch-label" }, buy ? "Long bracket" : "Short bracket");
  return svg;
}

export function schematic(spec: StrategySpec): HTMLElement {
  const d = describe(spec);
  const row = (k: string, v: string) =>
    h("div", { class: "sch-row" }, h("dt", { text: k }), h("dd", { text: v }));
  return h(
    "div",
    { class: "schematic", aria: { label: "Strategy schematic" } },
    diagram(spec),
    h(
      "dl",
      { class: "sch-words" },
      row("Entry", d.entry),
      row("Stop", d.stop),
      row("Target", d.target),
      row("Filters", d.filters),
      row("Session", d.session),
    ),
  );
}
