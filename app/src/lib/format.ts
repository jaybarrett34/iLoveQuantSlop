/** Number and time formatting used across the app. All prices are MNQ points (0.25 tick). */

export const TICK = 0.25;
/** MNQ dollars per tick. */
export const TICK_VALUE = 0.5;

export function price(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "--";
  return v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function usd(v: number | null | undefined, signed = true): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "--";
  const abs = Math.abs(v).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  if (!signed) return `$${abs}`;
  return `${v < 0 ? "-" : v > 0 ? "+" : ""}$${abs}`;
}

export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "--";
  return `${(v * 100).toFixed(digits)}%`;
}

export function num(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "--";
  return v.toFixed(digits);
}

/** Seconds since epoch (lightweight-charts UTCTimestamp) from an ISO time. */
export function epochSec(iso: string): number {
  return Math.floor(Date.parse(iso) / 1000);
}

/** HH:MM:SS in Central Time, the exchange clock for MNQ. */
export function ctTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", {
    hour12: false,
    timeZone: "America/Chicago",
  });
}

export function ctDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-CA", { timeZone: "America/Chicago" });
}

export function sideLabel(side: "buy" | "sell"): string {
  return side === "buy" ? "Buy" : "Sell";
}

/** Points to ticks. */
export function ticks(points: number): number {
  return Math.round(points / TICK);
}

/** "1 trade", "2 trades". Pass `many` for irregular plurals. */
export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}

/** A snake_case code as words: "stop_loss" reads "stop loss". */
export function words(code: string): string {
  return code.replaceAll("_", " ");
}
