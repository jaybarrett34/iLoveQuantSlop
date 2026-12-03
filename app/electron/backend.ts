/**
 * Owns the Python backend child process: spawn on start, health check, restart on
 * crash (bounded backoff), kill the whole process group on quit.
 *
 * If a healthy backend already answers at the URL when the app starts, it is used as
 * is ("external") and never spawned or killed.
 */

import { execFileSync, spawn } from "node:child_process";
import type { ChildProcess } from "node:child_process";

/**
 * The login shell's PATH, read once. An app launched from Finder gets launchd's short
 * PATH, so tools installed under nvm or Homebrew (like `claude`) are not found.
 * macOS only; elsewhere, on a timeout or on any error it is process.env.PATH.
 */
export class LoginShellPath {
  private cached: string | undefined | null = null;

  constructor(
    private readonly platform: NodeJS.Platform = process.platform,
    private readonly timeoutMs = 3000,
  ) {}

  get(): string | undefined {
    if (this.cached === null) this.cached = this.read();
    return this.cached;
  }

  private read(): string | undefined {
    const fallback = process.env.PATH;
    if (this.platform !== "darwin") return fallback;
    try {
      const out = execFileSync(process.env.SHELL || "/bin/zsh", ["-ilc", 'printf %s "$PATH"'], {
        encoding: "utf8",
        timeout: this.timeoutMs,
        stdio: ["ignore", "pipe", "ignore"],
      });
      // rc files may print banners first; PATH is the last line.
      const path = out.trim().split("\n").pop()?.trim();
      return path && path.includes("/") ? path : fallback;
    } catch {
      return fallback;
    }
  }
}

const loginPath = new LoginShellPath();

export type BackendPhase = "starting" | "ready" | "restarting" | "failed" | "external" | "stopped";

export interface BackendStatus {
  phase: BackendPhase;
  detail: string;
  restarts: number;
  command: string;
  logTail: string[];
}

export interface BackendOptions {
  /** Shell command line, for example `ilqs serve`. */
  command: string;
  /** Base URL the backend serves, for example http://127.0.0.1:8765. */
  url: string;
  /** Extra environment for the child. */
  env?: NodeJS.ProcessEnv;
  cwd?: string;
  maxRestarts?: number;
  startTimeoutMs?: number;
}

const LOG_LINES = 40;

export class BackendProcess {
  private child: ChildProcess | null = null;
  private status: BackendStatus;
  private readonly listeners = new Set<(s: BackendStatus) => void>();
  private healthTimer: ReturnType<typeof setTimeout> | null = null;
  private stopping = false;
  private readonly log: string[] = [];

  constructor(private readonly opts: BackendOptions) {
    this.status = { phase: "stopped", detail: "", restarts: 0, command: opts.command, logTail: [] };
  }

  get current(): BackendStatus {
    return { ...this.status, logTail: [...this.log] };
  }

  onStatus(fn: (s: BackendStatus) => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  /** Use an already running backend, or spawn one. */
  async start(): Promise<void> {
    this.stopping = false;
    if (await this.healthy()) {
      this.set("external", `using the backend already running at ${this.opts.url}`);
      return;
    }
    this.spawnChild();
  }

  /** Kill and start again (also resets the restart budget). */
  async restart(): Promise<BackendStatus> {
    if (this.status.phase === "external") return this.current;
    await this.stop();
    this.status.restarts = 0;
    this.stopping = false;
    this.spawnChild();
    return this.current;
  }

  /** Kill the child and its process group. Resolves when it has exited. */
  async stop(): Promise<void> {
    this.stopping = true;
    if (this.healthTimer) clearTimeout(this.healthTimer);
    const child = this.child;
    this.child = null;
    if (!child || child.exitCode !== null || child.signalCode !== null) {
      if (this.status.phase !== "external") this.set("stopped", "");
      return;
    }
    const exited = new Promise<void>((resolve) => child.once("exit", () => resolve()));
    this.signal(child, "SIGTERM");
    const timer = setTimeout(() => this.signal(child, "SIGKILL"), 3000);
    await exited;
    clearTimeout(timer);
    this.set("stopped", "");
  }

  private signal(child: ChildProcess, sig: NodeJS.Signals): void {
    try {
      if (process.platform !== "win32" && child.pid) process.kill(-child.pid, sig);
      else child.kill(sig);
    } catch {
      /* already gone */
    }
  }

  private spawnChild(): void {
    this.set(this.status.restarts ? "restarting" : "starting", `running ${this.opts.command}`);
    const child = spawn(this.opts.command, {
      shell: true,
      cwd: this.opts.cwd,
      env: { ...process.env, PATH: loginPath.get(), ...this.opts.env },
      detached: process.platform !== "win32",
      stdio: ["ignore", "pipe", "pipe"],
    });
    this.child = child;
    const collect = (buf: Buffer) => {
      for (const line of buf.toString().split("\n")) {
        if (!line.trim()) continue;
        this.log.push(line.slice(0, 400));
        if (this.log.length > LOG_LINES) this.log.shift();
      }
    };
    child.stdout?.on("data", collect);
    child.stderr?.on("data", collect);
    child.on("error", (err) => this.set("failed", err.message));
    child.on("exit", (code, sig) => this.onExit(child, code, sig));
    void this.waitHealthy(child, Date.now());
  }

  private onExit(child: ChildProcess, code: number | null, sig: NodeJS.Signals | null): void {
    if (child !== this.child || this.stopping) return;
    this.child = null;
    if (this.healthTimer) clearTimeout(this.healthTimer);
    const why = `backend exited (${sig ?? `code ${code}`})`;
    if (this.status.restarts >= (this.opts.maxRestarts ?? 5)) {
      this.set("failed", `${why}; gave up after ${this.status.restarts} restarts`);
      return;
    }
    this.status.restarts += 1;
    this.set("restarting", why);
    const delay = Math.min(500 * 2 ** (this.status.restarts - 1), 8000);
    setTimeout(() => {
      if (!this.stopping) this.spawnChild();
    }, delay);
  }

  private async waitHealthy(child: ChildProcess, started: number): Promise<void> {
    if (child !== this.child || this.stopping) return;
    if (await this.healthy()) {
      // A backend that came up healthy earns back its restart budget, so a crash hours
      // later is restarted too (the budget only stops a crash loop at startup).
      this.status.restarts = 0;
      this.set("ready", `healthy at ${this.opts.url}`);
      this.healthTimer = setTimeout(() => void this.watch(child), 5000);
      return;
    }
    if (Date.now() - started > (this.opts.startTimeoutMs ?? 60_000)) {
      this.set("failed", "backend did not become healthy in time");
      return;
    }
    this.healthTimer = setTimeout(() => void this.waitHealthy(child, started), 500);
  }

  /** After start: a hung backend (alive but not answering) is killed so onExit restarts it. */
  private async watch(child: ChildProcess, misses = 0): Promise<void> {
    if (child !== this.child || this.stopping) return;
    const ok = await this.healthy();
    if (!ok && misses + 1 >= 3) {
      this.signal(child, "SIGKILL");
      return;
    }
    this.healthTimer = setTimeout(() => void this.watch(child, ok ? 0 : misses + 1), 5000);
  }

  private async healthy(): Promise<boolean> {
    try {
      const res = await fetch(`${this.opts.url}/health`, { signal: AbortSignal.timeout(2000) });
      return res.ok;
    } catch {
      return false;
    }
  }

  private set(phase: BackendPhase, detail: string): void {
    this.status = { ...this.status, phase, detail };
    const snap = this.current;
    for (const fn of this.listeners) fn(snap);
  }
}
