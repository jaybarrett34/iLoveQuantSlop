/**
 * Playwright fixtures: launch the real Electron app (dist-electron/main.js), which itself
 * spawns the backend as a child process, exactly as in production.
 *
 * Each test gets its own port and data tree, so tests never share state.
 */

import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { _electron as electron, test as base, expect } from "@playwright/test";
import type { ElectronApplication, Locator, Page } from "@playwright/test";

const APP_DIR = path.resolve(__dirname, "..", "..");
export const SHOTS = path.join(APP_DIR, "test-results");

function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.listen(0, "127.0.0.1", () => {
      const addr = srv.address();
      srv.close(() =>
        addr && typeof addr === "object" ? resolve(addr.port) : reject(new Error("no port")),
      );
    });
  });
}

const REPO = path.resolve(APP_DIR, "..");
const REAL_CLI = path.join(REPO, ".venv", "bin", "ilqs");

/**
 * Which backend the suite drives: the real FastAPI app in fake-provider mode when the
 * repo venv has the `ilqs` CLI (or ILQS_E2E_BACKEND=real), else the mock. Force the mock
 * with ILQS_E2E_BACKEND=mock.
 */
export const BACKEND_KIND: "real" | "mock" =
  process.env.ILQS_E2E_BACKEND === "mock"
    ? "mock"
    : process.env.ILQS_E2E_BACKEND === "real" || fs.existsSync(REAL_CLI)
      ? "real"
      : "mock";

export interface Backend {
  kind: "real" | "mock";
  url: string;
  /** Per-test data tree: strategies/, labels/, results/, artifacts/. */
  dataDir: string;
  command: string;
  env: Record<string, string>;
  get<T>(p: string): Promise<T>;
}

export interface Fixtures {
  backend: Backend;
  app: ElectronApplication;
  page: Page;
}

/** A fresh data tree: seed strategies, one results file and a small review queue. */
function seedData(dir: string): void {
  for (const sub of ["strategies", "labels", "results", "artifacts", "cache"]) {
    fs.mkdirSync(path.join(dir, sub), { recursive: true });
  }
  const seeds = path.join(REPO, "strategies");
  for (const f of fs.readdirSync(seeds).filter((x) => x.endsWith(".yml"))) {
    fs.copyFileSync(path.join(seeds, f), path.join(dir, "strategies", f));
  }
  const data = path.join(__dirname, "data");
  fs.copyFileSync(path.join(data, "smoke.json"), path.join(dir, "results", "smoke.json"));
  fs.copyFileSync(
    path.join(data, "reviews_to_score.jsonl"),
    path.join(dir, "labels", "reviews_to_score.jsonl"),
  );
}

export const test = base.extend<Fixtures>({
  // Playwright requires an object pattern here even when the fixture has no dependencies.
  // eslint-disable-next-line no-empty-pattern
  backend: async ({}, use) => {
    const port = await freePort();
    const url = `http://127.0.0.1:${port}`;
    const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), "ilqs-e2e-"));
    seedData(dataDir);
    const mock = `node ${JSON.stringify(path.join(APP_DIR, "tests", "mock-backend", "server.mjs"))}`;
    const command =
      BACKEND_KIND === "real"
        ? `${JSON.stringify(REAL_CLI)} serve --host 127.0.0.1 --port ${port}`
        : mock;
    const env: Record<string, string> = {
      ILQS_PROVIDER: "fake",
      ILQS_STRATEGIES_DIR: path.join(dataDir, "strategies"),
      ILQS_LABELS_DIR: path.join(dataDir, "labels"),
      ILQS_RESULTS_DIR: path.join(dataDir, "results"),
      ILQS_ARTIFACTS_DIR: path.join(dataDir, "artifacts"),
      ILQS_CACHE_DIR: path.join(dataDir, "cache"),
      MOCK_PORT: String(port),
      MOCK_DATA_DIR: dataDir,
      MOCK_PACE_SECONDS: process.env.MOCK_PACE_SECONDS ?? "10",
      MOCK_BAR_MS: "1000",
    };
    const get = async <T>(p: string): Promise<T> => (await (await fetch(url + p)).json()) as T;
    await use({ kind: BACKEND_KIND, url, dataDir, command, env, get });
    fs.rmSync(dataDir, { recursive: true, force: true });
  },

  app: async ({ backend }, use) => {
    const userData = fs.mkdtempSync(path.join(os.tmpdir(), "ilqs-ud-"));
    const app = await electron.launch({
      args: ["--no-sandbox", "--disable-gpu", APP_DIR],
      cwd: APP_DIR,
      env: {
        ...(process.env as Record<string, string>),
        ...backend.env,
        ILQS_BACKEND_URL: backend.url,
        ILQS_BACKEND_CMD: backend.command,
        ILQS_BACKEND_CWD: REPO,
        ILQS_USER_DATA: userData,
      },
    });
    await use(app);
    await app.close();
    fs.rmSync(userData, { recursive: true, force: true });
  },

  page: async ({ app }, use) => {
    const page = await app.firstWindow();
    await page.waitForLoadState("domcontentloaded");
    await expect(page.getByRole("status", { name: "Backend connected" })).toBeVisible({
      timeout: 60_000,
    });
    await use(page);
  },
});

/** Skip a test whose flow needs the assistant to return ui_actions (mock only today). */
export function needsScriptedChat(backend: Backend): void {
  test.skip(
    backend.kind === "real",
    "the real backend in fake mode returns text only from /chat (no tool calls, no ui_actions)",
  );
}

export { expect };

/** Resize the window's content area (the renderer viewport). */
export async function setViewport(
  app: ElectronApplication,
  page: Page,
  width: number,
  height: number,
): Promise<void> {
  await app.evaluate(
    ({ BrowserWindow }, [w, h]) => {
      const win = BrowserWindow.getAllWindows()[0];
      win?.setMinimumSize(800, 500);
      win?.setContentSize(w as number, h as number);
    },
    [width, height],
  );
  await expect
    .poll(() => page.evaluate(() => [window.innerWidth, window.innerHeight]))
    .toEqual([width, height]);
}

export function tab(page: Page, name: string): Locator {
  return page.getByRole("tab", { name, exact: true });
}

export function assistant(page: Page): Locator {
  return page.getByRole("complementary", { name: "Assistant" });
}

export function liveOrders(page: Page): Locator {
  return page.getByRole("region", { name: "Live orders" });
}

/** Number of bars the desk chart host reports (data-bars, set by PriceChart). */
export async function chartBars(page: Page, label: string): Promise<number> {
  return Number((await page.getByRole("img", { name: label }).getAttribute("data-bars")) ?? "0");
}

export async function shot(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`) });
}

export async function send(page: Page, text: string): Promise<void> {
  const box = page.getByRole("textbox", { name: "Message the assistant" });
  await box.fill(text);
  await box.press("Enter");
}
