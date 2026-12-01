/** Small motion helpers for the chat: the spinning logo and the progressive text reveal. */

const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/** The app mark (a candle inside a ring), spinning while the assistant works. */
export function spinnerLogo(size = 16): SVGSVGElement {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "spin-logo");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  const ring = document.createElementNS(ns, "circle");
  for (const [k, v] of Object.entries({ cx: "8", cy: "8", r: "6.5", fill: "none" })) {
    ring.setAttribute(k, v);
  }
  ring.setAttribute("class", "spin-ring");
  const wick = document.createElementNS(ns, "path");
  wick.setAttribute("d", "M8 3.5v9");
  wick.setAttribute("class", "spin-wick");
  const body = document.createElementNS(ns, "rect");
  for (const [k, v] of Object.entries({ x: "6", y: "5.5", width: "4", height: "5", rx: "0.6" })) {
    body.setAttribute(k, v);
  }
  body.setAttribute("class", "spin-body");
  svg.append(ring, wick, body);
  return svg;
}

/**
 * Writes ``text`` into ``el`` a few characters per frame. Total time is capped (about
 * 1.2 s), so long replies are not slower to read. Instant with reduced motion.
 */
export function reveal(el: HTMLElement, text: string, onStep?: () => void): Promise<void> {
  if (reduced() || text.length < 24) {
    el.textContent = text;
    onStep?.();
    return Promise.resolve();
  }
  const frames = Math.min(72, Math.max(12, Math.ceil(text.length / 6)));
  const per = Math.ceil(text.length / frames);
  el.dataset.revealing = "true";
  return new Promise((resolve) => {
    let i = 0;
    const tick = () => {
      i = Math.min(text.length, i + per);
      el.textContent = text.slice(0, i);
      onStep?.();
      if (i < text.length) requestAnimationFrame(tick);
      else {
        delete el.dataset.revealing;
        resolve();
      }
    };
    requestAnimationFrame(tick);
  });
}
