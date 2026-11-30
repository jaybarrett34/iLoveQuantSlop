import { assistant, expect, liveOrders, setViewport, shot, tab, test } from "./fixtures";
import { findOverflows, pageScroll, visiblePanels } from "./layout";

const VIEWPORTS: [number, number][] = [
  [1280, 720],
  [1920, 1080],
  [1024, 768],
];
/** Panels each tab must render, so the overflow check always has something to check. */
const TABS: [string, string[]][] = [
  ["Desk", ["chart", "chat", "live-orders"]],
  ["Strategies", ["strategies-list", "strategies-editor", "live-orders"]],
  ["Results", ["live-orders"]],
  ["Labels", ["review", "scores", "live-orders"]],
  ["Journal", ["journal", "live-orders"]],
];

test("every tab fits its panels at each viewport, composer and live-orders bar visible", async ({
  app,
  page,
}) => {
  // Load content that makes panels tall or wide: a strategy, a results file, a review.
  await expect(page.getByRole("option").first()).toBeAttached();
  for (const [w, h] of VIEWPORTS) {
    await setViewport(app, page, w, h);
    for (const [name, panels] of TABS) {
      await tab(page, name).click();
      await expect(tab(page, name)).toHaveAttribute("aria-selected", "true");
      await expect(liveOrders(page)).toBeInViewport({ ratio: 1 });
      await expect(liveOrders(page).getByRole("button", { name: "Flatten" })).toBeVisible();
      if (name === "Desk") {
        await expect(page.getByRole("textbox", { name: "Message the assistant" })).toBeInViewport({
          ratio: 1,
        });
        await expect(
          assistant(page).getByRole("button", { name: "Replay a strategy" }),
        ).toBeVisible();
      }
      const shown = await visiblePanels(page);
      expect(shown, `${name} panels`).toEqual(expect.arrayContaining(panels));
      if (name === "Results") expect(shown.some((p) => p.startsWith("result-"))).toBe(true);
      expect(await findOverflows(page), `${name} at ${w}x${h}`).toEqual([]);
      expect(await pageScroll(page), `${name} page scroll at ${w}x${h}`).toEqual([0, 0]);
      await shot(page, `layout-${name.toLowerCase()}-${w}x${h}`);
    }
  }
});

test("the assistant message area grows with the window height", async ({ app, page }) => {
  const log = assistant(page).getByRole("log", { name: "Conversation" });
  await setViewport(app, page, 1280, 720);
  const small = (await log.boundingBox())?.height ?? 0;
  await setViewport(app, page, 1920, 1080);
  await expect
    .poll(async () => (await log.boundingBox())?.height ?? 0)
    .toBeGreaterThan(small + 300);
});
