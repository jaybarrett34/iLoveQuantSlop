/**
 * Electron main process: single-instance lock, one window, and the Python backend
 * child process (spawn, health check, restart on crash, kill on quit).
 *
 * Environment:
 *   ILQS_BACKEND_CMD   backend command line (default `uv run ilqs serve`, falling back to `ilqs serve`)
 *   ILQS_BACKEND_URL   backend base URL (default http://127.0.0.1:8765)
 *   ILQS_BACKEND_CWD   working directory for the backend (default: the repo root)
 *   ILQS_USER_DATA     userData folder (tests use a temp folder)
 *   VITE_DEV_SERVER_URL  load the renderer from Vite instead of dist/
 */

import path from "node:path";
import { BrowserWindow, Menu, app, ipcMain, session, shell } from "electron";
import { BackendProcess } from "./backend";
import { isTerminalTask, openTerminal } from "./terminal";

const BACKEND_URL = process.env.ILQS_BACKEND_URL ?? "http://127.0.0.1:8765";
// `ilqs` lives in the project venv, so a GUI-launched app must go through uv; plain `ilqs` is the fallback.
const BACKEND_CMD = process.env.ILQS_BACKEND_CMD ?? "uv run ilqs serve || ilqs serve";

if (process.env.ILQS_USER_DATA) app.setPath("userData", process.env.ILQS_USER_DATA);

const BACKEND_CWD = process.env.ILQS_BACKEND_CWD ?? path.resolve(__dirname, "..", "..");

const backend = new BackendProcess({ command: BACKEND_CMD, url: BACKEND_URL, cwd: BACKEND_CWD });

let win: BrowserWindow | null = null;

function createWindow(): BrowserWindow {
  const w = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1024,
    minHeight: 640,
    backgroundColor: "#121314",
    title: "iLoveQuantSlop",
    // Layout tests size the window to 1920x1080 even on smaller laptop screens (macOS clamps otherwise).
    enableLargerThanScreen: process.env.ILQS_E2E === "1",
    show: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
    },
  });
  w.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//.test(url)) void shell.openExternal(url);
    return { action: "deny" };
  });
  const dev = process.env.VITE_DEV_SERVER_URL;
  if (dev) void w.loadURL(dev);
  else void w.loadFile(path.join(__dirname, "..", "dist", "index.html"));
  w.on("closed", () => {
    if (win === w) win = null;
  });
  return w;
}

function buildMenu(): void {
  const send = (item: string) => win?.webContents.send("ilqs:menu", item);
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      { role: "fileMenu" },
      { role: "editMenu" },
      { role: "viewMenu" },
      { role: "windowMenu" },
      { label: "Help", submenu: [{ label: "About iLoveQuantSlop", click: () => send("about") }] },
    ]),
  );
}

function registerIpc(): void {
  ipcMain.handle("ilqs:config", () => ({
    backendUrl: BACKEND_URL,
    version: app.getVersion(),
    electron: process.versions.electron,
    platform: process.platform,
  }));
  ipcMain.handle("ilqs:backend-status", () => backend.current);
  ipcMain.handle("ilqs:backend-restart", () => backend.restart());
  ipcMain.handle("ilqs:open-external", (_e, url: unknown) => {
    if (typeof url === "string" && /^https?:\/\//.test(url)) return shell.openExternal(url);
    return undefined;
  });
  ipcMain.handle("ilqs:open-terminal", async (_e, task: unknown) => {
    if (!isTerminalTask(task)) throw new Error("unknown terminal task");
    await openTerminal(task, BACKEND_CWD);
  });
  backend.onStatus((s) => win?.webContents.send("ilqs:backend-status", s));
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (!win) return;
    if (win.isMinimized()) win.restore();
    win.focus();
  });

  void app.whenReady().then(() => {
    // Microphone only (dictation and hands-free voice); every other permission is refused.
    session.defaultSession.setPermissionRequestHandler((_wc, perm, cb, details) => {
      const types = "mediaTypes" in details ? (details.mediaTypes ?? []) : [];
      cb(perm === "media" && types.every((t) => t === "audio"));
    });
    session.defaultSession.setPermissionCheckHandler((_wc, perm) => perm === "media");
    registerIpc();
    buildMenu();
    win = createWindow();
    void backend.start();
    app.on("activate", () => {
      if (!win) win = createWindow();
    });
  });

  let quitting = false;
  app.on("before-quit", (e) => {
    if (quitting) return;
    quitting = true;
    e.preventDefault();
    void backend.stop().finally(() => app.quit());
  });

  app.on("window-all-closed", () => app.quit());
}
