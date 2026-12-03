import fs from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";
import type { Backend } from "./fixtures";
import {
  assistant,
  chartBars,
  expect,
  hasMark,
  liveOrders,
  markNode,
  paintedZones,
  send,
  shot,
  tab,
  test,
  watchZonePaint,
} from "./fixtures";

interface DeskState {
  working: { client_id: string; side: string; price: number; source: string }[];
  position_qty: number;
}

/** Minimal CSV reader for label files (cells here hold no commas or quotes). */
function readCsv(text: string): Record<string, string>[] {
  const [head, ...lines] = text.trimEnd().split("\n");
  const cols = (head ?? "").split(",");
  return lines.map((l) => Object.fromEntries(l.split(",").map((v, i) => [cols[i] ?? "", v])));
}

/** Draft a buy ticket from the chat and approve it; the broker gains exactly one order. */
async function draftAndApprove(page: Page, backend: Backend): Promise<void> {
  const tickets = assistant(page).getByRole("article", { name: "Order ticket" });
  const n = await tickets.count();
  await send(page, "buy one at the market low");
  // Wait for this draft's card, not an earlier one.
  await expect(tickets).toHaveCount(n + 1);
  const ticket = tickets.nth(n);
  await expect(ticket).toBeVisible();
  // Drafting alone must not send: the order count moves only on Approve.
  const before = (await backend.get<DeskState>("/state")).working.length;
  await ticket.getByRole("button", { name: "Approve limit" }).click();
  await expect(ticket.getByRole("status")).toContainText("Working at broker");
  expect((await backend.get<DeskState>("/state")).working).toHaveLength(before + 1);
}

async function waitForBacktest(page: Page): Promise<void> {
  await expect(page.getByRole("status", { name: "Backtest progress" })).toContainText("Complete", {
    timeout: 60_000,
  });
}

test("Approve limit on a ticket reaches the paper broker", async ({ page, backend }) => {
  await draftAndApprove(page, backend);
  const working = liveOrders(page).getByLabel("Working");
  await expect(working).toContainText("Buy 1 @");
  const state = await backend.get<DeskState>("/state");
  expect(state.working).toHaveLength(1);
  expect(state.working[0]?.side).toBe("buy");
  // Sent by the human click, not released by auto-approve at draft time.
  expect(state.working[0]?.source).toBe("ai_approved");
  await shot(page, "flow-approve");
});

test("Reject leaves the broker untouched", async ({ page, backend }) => {
  await send(page, "sell here");
  const ticket = assistant(page).getByRole("article", { name: "Order ticket" }).last();
  await ticket.getByRole("button", { name: "Reject" }).click();
  await expect(ticket.getByRole("status")).toHaveText("Rejected");
  expect((await backend.get<DeskState>("/state")).working).toHaveLength(0);
});

test("switching tabs keeps the chart and the working orders", async ({ page, backend }) => {
  await expect.poll(() => chartBars(page, "Live chart")).toBeGreaterThan(100);
  await draftAndApprove(page, backend);
  const host = page.getByRole("img", { name: "Live chart" });
  // The chart draws on canvases it creates; there is no role for a canvas.
  const canvas = host.locator("canvas").first();
  await markNode(host, "same-chart");
  await markNode(canvas, "same-chart");
  const before = await chartBars(page, "Live chart");
  for (const name of ["Strategies", "Results", "Labels", "Journal", "Desk"]) {
    await tab(page, name).click();
    await expect(tab(page, name)).toHaveAttribute("aria-selected", "true");
    await expect(liveOrders(page).getByLabel("Working")).toContainText("Buy 1 @");
  }
  // Same host and canvas nodes (a remount or clone loses the JS property), still live.
  expect(await hasMark(host, "same-chart")).toBe(true);
  expect(await hasMark(canvas, "same-chart")).toBe(true);
  await expect.poll(() => chartBars(page, "Live chart")).toBeGreaterThan(before);
  await tab(page, "Journal").click();
  await expect(page.getByRole("list", { name: "Journal entries" })).toContainText(
    "Approved Buy 1 limit",
  );
});

test("replay animates to completion and draws trade boxes", async ({ page }) => {
  await tab(page, "Strategies").click();
  await page.getByRole("option", { name: "vwap_trend" }).click();
  await expect(page.getByRole("textbox", { name: "Strategy YAML" })).toHaveValue(
    /name: vwap_trend/,
  );
  await watchZonePaint(page, "Backtest chart");
  const started = Date.now();
  await page.getByRole("button", { name: "Run backtest" }).click();
  await expect(tab(page, "Desk")).toHaveAttribute("aria-selected", "true");
  const chart = page.getByRole("img", { name: "Backtest chart" });
  await expect(chart).toBeVisible();
  await expect.poll(() => chartBars(page, "Backtest chart")).toBeGreaterThan(0);
  await waitForBacktest(page);
  // Paced by the backend to about 10 seconds: it must not arrive all at once.
  expect(Date.now() - started).toBeGreaterThan(5_000);
  expect(Number(await chart.getAttribute("data-zones"))).toBeGreaterThan(0);
  // The boxes were painted, not just stored: green target and red stop rectangles.
  await expect.poll(async () => (await paintedZones(page)).tp).toBeGreaterThan(0);
  expect((await paintedZones(page)).sl).toBeGreaterThan(0);
  await expect(assistant(page).getByRole("article", { name: "Backtest summary" })).toBeVisible();
  const fills = assistant(page).getByRole("list", { name: "Fills" }).last();
  await expect(fills.getByRole("listitem").first()).toHaveText(/\d\d:\d\d:\d\d/);
  await shot(page, "flow-replay");
});

test("the Replay a strategy prompt starts a replay from the chat", async ({ page }) => {
  await assistant(page).getByRole("button", { name: "Replay a strategy" }).click();
  await waitForBacktest(page);
  expect(await chartBars(page, "Backtest chart")).toBeGreaterThan(0);
});

test("Monte Carlo shows one simulated session and a summary card", async ({ page }) => {
  await assistant(page).getByRole("button", { name: "Run Monte Carlo" }).click();
  await waitForBacktest(page);
  const card = assistant(page).getByRole("article", { name: "Monte Carlo summary" });
  await expect(card).toBeVisible();
  await expect(card).toContainText("100 simulated sessions");
  await expect(card.getByText("Median run")).toBeVisible();
  expect(await chartBars(page, "Backtest chart")).toBeGreaterThan(0);
  await shot(page, "flow-monte-carlo");
});

test("strategy confirm window saves the YAML", async ({ page, backend }) => {
  await tab(page, "Strategies").click();
  await page.getByRole("button", { name: "New strategy" }).click();
  const dlg = page.getByRole("dialog", { name: /Confirm strategy/ });
  await expect(dlg).toBeVisible();
  await expect(dlg.getByLabel("Strategy schematic")).toContainText("Entry");
  await expect(dlg.getByRole("textbox", { name: "Strategy YAML" })).toHaveValue(
    /name: my_pullback/,
  );
  await shot(page, "flow-confirm-strategy");
  await dlg.getByRole("button", { name: "Confirm" }).click();
  await expect(dlg).toBeHidden();
  const file = path.join(backend.dataDir, "strategies", "my_pullback.yml");
  await expect.poll(() => fs.existsSync(file)).toBe(true);
  expect(fs.readFileSync(file, "utf8")).toContain("ema20");
  await expect(page.getByRole("option", { name: "my_pullback" })).toBeVisible();
});

test("an assistant proposal opens the confirm window", async ({ page, backend }) => {
  await send(page, "propose a new strategy for the open");
  const dlg = page.getByRole("dialog", { name: /Confirm strategy/ });
  await expect(dlg.getByRole("textbox", { name: "Strategy YAML" })).toHaveValue(
    /name: assistant_orb/,
  );
  await dlg.getByRole("button", { name: "Confirm" }).click();
  await expect(dlg).toBeHidden();
  expect(fs.existsSync(path.join(backend.dataDir, "strategies", "assistant_orb.yml"))).toBe(true);
});

test("Discard closes the confirm window without saving", async ({ page, backend }) => {
  await tab(page, "Strategies").click();
  await page.getByRole("button", { name: "New strategy" }).click();
  const dlg = page.getByRole("dialog", { name: /Confirm strategy/ });
  await dlg.getByRole("button", { name: "Discard" }).click();
  await expect(dlg).toBeHidden();
  expect(fs.existsSync(path.join(backend.dataDir, "strategies", "my_pullback.yml"))).toBe(false);
});

test("a label save writes one row", async ({ page, backend }) => {
  await tab(page, "Labels").click();
  const scores = page.getByRole("region", { name: "Scores" });
  await expect(scores.getByRole("radiogroup", { name: "Setup read" })).toBeVisible();
  await expect(scores.getByText("No hindsight", { exact: false }).first()).toBeVisible();
  const save = scores.getByRole("button", { name: "Save and next" });
  await save.click();
  await expect(scores.getByRole("status").last()).toContainText("Pick a score");
  for (const dim of ["Setup read", "Execution", "Rule adherence", "Lesson quality", "Overall"]) {
    await scores.getByRole("radio", { name: `${dim} 4` }).click();
  }
  await scores.getByRole("textbox", { name: "Note" }).fill("clear review");
  await save.click();
  await expect(page.getByRole("status", { name: "Progress" })).toContainText("1 of 20");
  const csv = fs.readFileSync(path.join(backend.dataDir, "labels", "review_scores.csv"), "utf8");
  expect(csv).not.toContain("\r");
  const rows = readCsv(csv);
  expect(rows).toHaveLength(1);
  expect(rows[0]).toMatchObject({
    setup_read: "4",
    overall: "4",
    note: "clear review",
    rater: "osamah",
  });
  expect(rows[0]?.review_id).toBe("r001");
  await shot(page, "flow-labels");
});

test("Labels has no research-questions tab and can generate reviews to rate", async ({ page }) => {
  await tab(page, "Labels").click();
  await expect(page.getByRole("tab", { name: "Research questions" })).toHaveCount(0);
  await page.getByRole("button", { name: "Generate reviews to rate" }).click();
  await expect(page.getByText(/Queued \d+ reviews \(stub\/template\)/)).toBeVisible();
});

test("Journal, Results and Strategies each have their own assistant", async ({ page }) => {
  for (const [name, label] of [
    ["Journal", "Journal assistant"],
    ["Results", "Results assistant"],
    ["Strategies", "Strategy assistant"],
  ] as const) {
    await tab(page, name).click();
    await expect(page.getByRole("complementary", { name: label, exact: true })).toBeVisible();
  }
});

test("Results shows a panel per test with its caption", async ({ page }) => {
  await tab(page, "Results").click();
  const panel = page.getByRole("region", { name: "Net skill against a coin" });
  await expect(panel).toBeVisible();
  await expect(panel.getByText("What this means")).toBeVisible();
  await expect(panel).toContainText("no evidence of skill");
});

test("+ Add model registers an OpenAI-compatible endpoint", async ({ page, backend }) => {
  await assistant(page).getByRole("button", { name: "Model" }).click();
  await page.getByRole("menuitem", { name: "+ Add model" }).click();
  const dlg = page.getByRole("dialog", { name: "Add model" });
  await dlg.getByRole("textbox", { name: "Name" }).fill("local_llama");
  await dlg.getByRole("textbox", { name: "Model" }).fill("llama3.1:8b");
  await dlg.getByRole("button", { name: "Add model" }).click();
  await expect(dlg).toBeHidden();
  // Both backends run the fake provider, so the pill says so instead of naming a model;
  // the new model is still the selected one in the menu.
  const pill = assistant(page).getByRole("button", { name: "Model" });
  await expect(pill).toHaveText("Offline demo");
  await pill.click();
  await expect(page.getByRole("menuitemradio", { name: /local_llama/ })).toHaveAttribute(
    "aria-checked",
    "true",
  );
  const models = await backend.get<{ models: { name: string; base_url: string | null }[] }>(
    "/settings/models",
  );
  expect(models.models.find((m) => m.name === "local_llama")?.base_url).toBe(
    "http://localhost:11434/v1",
  );
});

test("Cancel all clears the working orders", async ({ page, backend }) => {
  await draftAndApprove(page, backend);
  await liveOrders(page).getByRole("button", { name: "Cancel all" }).click();
  await expect(liveOrders(page).getByLabel("Working")).toHaveText("None");
  expect((await backend.get<DeskState>("/state")).working).toHaveLength(0);
});

test("Flatten cancels the working orders and leaves the desk flat", async ({ page, backend }) => {
  await draftAndApprove(page, backend);
  await liveOrders(page).getByRole("button", { name: "Flatten" }).click();
  await expect(liveOrders(page).getByLabel("Working")).toHaveText("None");
  await expect(liveOrders(page).getByLabel("Position")).toHaveText("Flat");
  const state = await backend.get<DeskState>("/state");
  expect(state.working).toHaveLength(0);
  expect(state.position_qty).toBe(0);
  await tab(page, "Journal").click();
  await expect(page.getByRole("list", { name: "Journal entries" })).toContainText("Flattened");
});

test("Clear chat empties the conversation and drops an unsent ticket", async ({ page, backend }) => {
  const chat = assistant(page);
  const tickets = chat.getByRole("article", { name: "Order ticket" });
  await send(page, "buy one at the market low");
  await expect(tickets).toHaveCount(1);
  await chat.getByRole("button", { name: "Clear chat" }).click();
  await expect(tickets).toHaveCount(0);
  await expect(chat.getByRole("log")).toContainText("I read the MNQ chart");
  expect((await backend.get<DeskState>("/state")).working).toHaveLength(0);
});

test("typing confirm approves the pending ticket", async ({ page, backend }) => {
  const tickets = assistant(page).getByRole("article", { name: "Order ticket" });
  await send(page, "buy one at the market low");
  await expect(tickets).toHaveCount(1);
  await send(page, "confirm");
  await expect(tickets.first().getByRole("status")).toContainText("Working at broker");
  expect((await backend.get<DeskState>("/state")).working).toHaveLength(1);
});

test("a saved strategy proposed again does not reopen the window", async ({ page }) => {
  await send(page, "propose a new strategy for the open");
  const dlg = page.getByRole("dialog", { name: /Confirm strategy/ });
  await dlg.getByRole("button", { name: "Confirm" }).click();
  await expect(dlg).toBeHidden();
  const cards = assistant(page).getByRole("article", { name: "Proposed strategy" });
  const n = await cards.count();
  await send(page, "propose a new strategy for the open");
  await expect(cards).toHaveCount(n + 1);
  await expect(dlg).toBeHidden();
});
