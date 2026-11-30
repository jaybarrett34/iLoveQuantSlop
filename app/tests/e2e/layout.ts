/**
 * Layout checks run inside the page. A panel is any element with data-panel. An element
 * "overflows its panel" when it is visible, its nearest clipping ancestor is the panel
 * itself (so nothing inside scrolls or clips it), and its box sticks out of the panel.
 */

import type { Page } from "@playwright/test";

export interface Overflow {
  panel: string;
  element: string;
  text: string;
  box: [number, number, number, number];
  bounds: [number, number, number, number];
}

export function findOverflows(page: Page): Promise<Overflow[]> {
  return page.evaluate(() => {
    const out: {
      panel: string;
      element: string;
      text: string;
      box: [number, number, number, number];
      bounds: [number, number, number, number];
    }[] = [];
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const clips = (el: Element) => {
      const s = getComputedStyle(el);
      return s.overflowX !== "visible" || s.overflowY !== "visible";
    };
    const describe = (el: Element) =>
      `${el.tagName.toLowerCase()}${el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : ""}`;
    for (const panel of document.querySelectorAll<HTMLElement>("[data-panel]")) {
      if (!panel.offsetParent && getComputedStyle(panel).position !== "fixed") continue;
      const p = panel.getBoundingClientRect();
      const name = panel.dataset.panel ?? "";
      if (p.left < -1 || p.top < -1 || p.right > vw + 1 || p.bottom > vh + 1) {
        out.push({
          panel: name,
          element: "(panel)",
          text: "",
          box: [p.left, p.top, p.right, p.bottom],
          bounds: [0, 0, vw, vh],
        });
      }
      for (const el of panel.querySelectorAll<HTMLElement>("*")) {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (getComputedStyle(el).visibility === "hidden") continue;
        let a = el.parentElement;
        while (a && a !== panel && !clips(a)) a = a.parentElement;
        if (a !== panel) continue;
        if (
          r.left < p.left - 1 ||
          r.right > p.right + 1 ||
          r.top < p.top - 1 ||
          r.bottom > p.bottom + 1
        ) {
          out.push({
            panel: name,
            element: describe(el),
            text: (el.textContent ?? "").slice(0, 40),
            box: [r.left, r.top, r.right, r.bottom],
            bounds: [p.left, p.top, p.right, p.bottom],
          });
        }
      }
    }
    return out;
  });
}

/** data-panel names of the panels currently rendered (so an empty overflow list is not vacuous). */
export function visiblePanels(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("[data-panel]")]
      .filter((p) => p.getClientRects().length > 0 && p.getBoundingClientRect().width > 0)
      .map((p) => p.dataset.panel ?? ""),
  );
}

/** How far the document scrolls past the window, [x, y]; a fixed shell must not scroll. */
export function pageScroll(page: Page): Promise<[number, number]> {
  return page.evaluate(() => {
    const d = document.documentElement;
    return [d.scrollWidth - window.innerWidth, d.scrollHeight - window.innerHeight];
  });
}
