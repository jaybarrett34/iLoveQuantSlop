import { defineConfig } from "@playwright/test";

// The suite launches the real Electron app (tests/e2e/fixtures.ts). One worker: each test
// owns an app window and a backend child process on its own port.
export default defineConfig({
  testDir: "tests/e2e",
  outputDir: "test-results/artifacts",
  timeout: 90_000,
  expect: { timeout: 20_000 },
  workers: 1,
  retries: 0,
  reporter: [["list"], ["json", { outputFile: "test-results/report.json" }]],
});
