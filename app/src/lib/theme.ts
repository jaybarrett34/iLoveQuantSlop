/** Read design tokens from CSS so canvas drawing (charts, SVG) matches the stylesheet. */

const cache = new Map<string, string>();

export function cssVar(name: string): string {
  const hit = cache.get(name);
  if (hit !== undefined) return hit;
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  cache.set(name, v);
  return v;
}
