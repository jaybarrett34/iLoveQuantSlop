/** Client-side indicators drawn on the chart. The backend computes the same EMA for the model. */

import type { Bar } from "../api/types";

/** EMA of closes, seeded with the first close; one value per bar from index ``length - 1``. */
export function emaSeries(bars: Bar[], length: number): { i: number; v: number }[] {
  if (length < 1 || bars.length < length) return [];
  const k = 2 / (length + 1);
  const out: { i: number; v: number }[] = [];
  let e = bars[0]!.c;
  bars.forEach((b, i) => {
    if (i > 0) e = b.c * k + e * (1 - k);
    if (i >= length - 1) out.push({ i, v: e });
  });
  return out;
}

export const EMA_COLORS = ["#e0a43a", "#4fa3e0", "#b07be0", "#58c08a", "#e06a6a", "#9aa3ad"];
