// Runs the Playwright suite, under xvfb-run when there is no display (CI, containers).
import { spawnSync } from "node:child_process";
import fs from "node:fs";

const args = ["playwright", "test", ...process.argv.slice(2)];
const xvfb = "/usr/bin/xvfb-run";
const headless = process.platform === "linux" && !process.env.DISPLAY;
const cmd = headless && fs.existsSync(xvfb) ? xvfb : "npx";
const full = cmd === xvfb ? ["-a", "-s", "-screen 0 2560x1600x24", "npx", ...args] : args;
const res = spawnSync(cmd, full, { stdio: "inherit" });
process.exit(res.status ?? 1);
