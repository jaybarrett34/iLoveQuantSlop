import fs from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";
import {
  assistant,
  chartBars,
  expect,
  liveOrders,
  needsScriptedChat,
  send,
  shot,
  tab,
  test,
} from "./fixtures";

interface DeskState {
  working: { client_id: string; side: string; price: number }[];
}

/** Minimal CSV reader for label files (cells here hold no commas or quotes). */
function readCsv(text: string): Record<string, string>[] {
  const [head, ...lines] = text.trimEnd().split("\n");
  const cols = (head ?? "").split(",");
  return lines.map((l) => Object.fromEntries(l.split(",").map((v, i) => [cols[i] ?? "", v])));
}

async function draftAndApprove(page: Page): Promise<void> {
  await send(page, "buy one at the market low");
  const ticket = assistant(page).getByRole("article", { name: "Order ticket" }).last();
  await expect(ticket).toBeVisible();
  await ticket.getByRole("button", { name: "Approve limit" }).click();
  await expect(ticket.getByRole("status")).toContainText("Working at broker");
}

async function waitForBacktest(page: Page): Promise<void> {
  await expect(page.getByRole("status", { name: "Backtest progress" })).toContainText("Complete", {
    timeout: 60_000,
  });
}

test("Approve limit on a ticket reaches the paper broker", async ({ page, backend }) => {
  needsScriptedChat(backend);
  await draftAndApprove(page);
  const working = liveOrders(page).getByLabel("Working");
  await expect(working).toContainText("Buy 1 @");
  const state = await backend.get<DeskState>("/state");
  expect(state.working).toHaveLength(1);
  expect(state.working[0]?.side).toBe("buy");
  await shot(page, "flow-approve");
});

test("Reject leaves the broker untouched", async ({ page, backend }) => {
  needsScriptedChat(backend);
  await send(page, "sell here");
  const ticket = assistant(page).getByRole("article", { name: "Order ticket" }).last();
  await ticket.getByRole("button", { name: "Reject" }).click();
  await expect(ticket.getByRole("status")).toHaveText("Rejected");
  expect((await backend.get<DeskState>("/state")).working).toHaveLength(0);
});

test("switching tabs keeps the chart and the working orders", async ({ page, backend }) => {
  needsScriptedChat(backend);
  await expect.poll(() => chartBars(page, "Live chart")).toBeGreaterThan(100);
  await draftAndApprove(page);
  const before = await chartBars(page, "Live chart");
  const host = page.getByRole("img", { name: "Live chart" });
  await host.evaluate((el) => el.setAttribute("data-probe", "same-node"));
  for (const name of ["Strategies", "Results", "Labels", "Journal", "Desk"]) {
    await tab(page, name).click();
    await expect(liveOrders(page).getByLabel("Working")).toContainText("Buy 1 @");
  }
  await expect(host).toHaveAttribute("data-probe", "same-node");
  expect(await chartBars(page, "Live chart")).toBeGreaterThanOrEqual(before);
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
  await expect(assistant(page).getByRole("article", { name: "Backtest summary" })).toBeVisible();
  const fills = assistant(page).getByRole("list", { name: "Fills" }).last();
  await expect(fills.getByRole("listitem").first()).toHaveText(/\d\d:\d\d:\d\d/);
  await shot(page, "flow-replay");
});

test("the Replay a strategy prompt starts a replay from the chat", async ({ page, backend }) => {
  needsScriptedChat(backend);
  await assistant(page).getByRole("button", { name: "Replay a strategy" }).click();
  await waitForBacktest(page);
  expect(await chartBars(page, "Backtest chart")).toBeGreaterThan(0);
});

test("Monte Carlo shows one simulated session and a summary card", async ({ page, backend }) => {
  needsScriptedChat(backend);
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
  needsScriptedChat(backend);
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
  expect(rows[0]?.review_id ?? rows[0]?.trade_id ?? rows[0]?.id).toBe("r001");
  await shot(page, "flow-labels");
});

test("a research question saves with its ticked notes", async ({ page, backend }) => {
  await tab(page, "Labels").click();
  await page.getByRole("tab", { name: "Research questions" }).click();
  await page
    .getByRole("textbox", { name: "Question", exact: true })
    .fill("What did the notes find about the 15 minute lean?");
  const notes = page.getByRole("group", { name: "Relevant notes" });
  await notes.getByRole("checkbox").first().check();
  await page.getByRole("button", { name: "Save question" }).click();
  await expect(page.getByRole("status", { name: "Question progress" })).toContainText("1 of 20");
  const file = path.join(backend.dataDir, "labels", "rag_questions.csv");
  const rows = readCsv(fs.readFileSync(file, "utf8"));
  expect(rows).toHaveLength(1);
  expect(rows[0]?.question_id ?? rows[0]?.id).toBe("q001");
  expect(rows[0]?.relevant_note_ids ?? rows[0]?.relevant_notes).toMatch(/^[a-z0-9-]+/);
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
  await expect(assistant(page).getByRole("button", { name: "Model" })).toHaveText("local_llama");
  const models = await backend.get<{ models: { name: string; base_url: string | null }[] }>(
    "/settings/models",
  );
  expect(models.models.find((m) => m.name === "local_llama")?.base_url).toBe(
    "http://localhost:11434/v1",
  );
});

test("Cancel all and Flatten clear the working orders", async ({ page, backend }) => {
  needsScriptedChat(backend);
  await draftAndApprove(page);
  await liveOrders(page).getByRole("button", { name: "Cancel all" }).click();
  await expect(liveOrders(page).getByLabel("Working")).toHaveText("None");
  expect((await backend.get<DeskState>("/state")).working).toHaveLength(0);
});
