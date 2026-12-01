/**
 * Opens a Terminal window for the two sign-in steps the app must not see:
 *   projectx      `ilqs.broker.credentials connect` (key typed hidden, stored in the Keychain)
 *   claude-login  the Claude CLI's own /login (subscription sign-in in the browser)
 * Only these fixed commands can run; the renderer passes a task name, never a command.
 */

import { execFile, spawn } from "node:child_process";

export type TerminalTask = "projectx" | "claude-login";

const quote = (s: string) => `'${s.replace(/'/g, `'\\''`)}'`;

function script(task: TerminalTask, cwd: string): string {
  const cd = `cd ${quote(cwd)}`;
  if (task === "projectx") {
    return `${cd} && clear && uv run python -m ilqs.broker.credentials connect; echo; echo 'Done. Return to iLoveQuantSlop and press Recheck.'`;
  }
  return `${cd} && clear && echo 'Type /login, finish in the browser, then /exit. Return to iLoveQuantSlop and press Recheck.' && echo && claude`;
}

export function isTerminalTask(v: unknown): v is TerminalTask {
  return v === "projectx" || v === "claude-login";
}

/** Resolves once the window is opened (not when the user finishes). */
export function openTerminal(task: TerminalTask, cwd: string): Promise<void> {
  const cmd = script(task, cwd);
  if (process.platform === "darwin") {
    const as = cmd.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
    const lines = ['tell application "Terminal"', "activate", `do script "${as}"`, "end tell"];
    return new Promise((resolve, reject) => {
      execFile(
        "osascript",
        lines.flatMap((l) => ["-e", l]),
        (err) => (err ? reject(err) : resolve()),
      );
    });
  }
  const term = process.platform === "win32" ? "cmd.exe" : "x-terminal-emulator";
  const args =
    process.platform === "win32"
      ? ["/c", "start", "cmd", "/k", cmd]
      : ["-e", "bash", "-lc", `${cmd}; exec bash`];
  spawn(term, args, { detached: true, stdio: "ignore" }).unref();
  return Promise.resolve();
}
