// Dev loop: Vite for the renderer, tsc for main, then Electron pointed at the Vite server.
import { spawn } from "node:child_process";

const run = (cmd, args, env = {}) =>
  spawn(cmd, args, { stdio: "inherit", shell: true, env: { ...process.env, ...env } });

const tsc = run("npx", ["tsc", "-p", "tsconfig.electron.json"]);
tsc.on("exit", (code) => {
  if (code) process.exit(code);
  const vite = run("npx", ["vite"]);
  const electron = run("npx", ["electron", "."], { VITE_DEV_SERVER_URL: "http://127.0.0.1:5173" });
  electron.on("exit", () => {
    vite.kill();
    process.exit(0);
  });
});
