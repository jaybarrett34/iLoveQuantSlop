/**
 * The narrow API the Electron preload exposes as window.ilqs. When the renderer runs in a
 * plain browser (vite dev without Electron) a fallback with the default backend URL is used.
 */

import { DEFAULT_BACKEND_URL } from "./api/client";

export type BackendPhase = "starting" | "ready" | "restarting" | "failed" | "external" | "stopped";

export interface BackendStatus {
  phase: BackendPhase;
  detail: string;
  restarts: number;
  command: string;
  logTail: string[];
}

export interface AppConfig {
  backendUrl: string;
  version: string;
  electron: string;
  platform: string;
}

export interface IlqsBridge {
  config(): Promise<AppConfig>;
  backendStatus(): Promise<BackendStatus>;
  onBackendStatus(fn: (s: BackendStatus) => void): () => void;
  restartBackend(): Promise<BackendStatus>;
  openExternal(url: string): Promise<void>;
  /** Opens Terminal for a hidden-key ProjectX connect or the Claude CLI login. Desktop only. */
  openTerminal?(task: "projectx" | "claude-login"): Promise<void>;
  onMenu(fn: (item: "about" | "settings") => void): () => void;
}

declare global {
  interface Window {
    ilqs?: IlqsBridge;
  }
}

const browserFallback: IlqsBridge = {
  config: async () => ({
    backendUrl: new URLSearchParams(location.search).get("backend") ?? DEFAULT_BACKEND_URL,
    version: "dev",
    electron: "none",
    platform: navigator.platform,
  }),
  backendStatus: async () => ({
    phase: "external",
    detail: "running in a browser; backend is not managed",
    restarts: 0,
    command: "",
    logTail: [],
  }),
  onBackendStatus: () => () => undefined,
  restartBackend: async () => browserFallback.backendStatus(),
  openExternal: async (url) => {
    window.open(url, "_blank", "noopener");
  },
  onMenu: () => () => undefined,
};

export const bridge: IlqsBridge = window.ilqs ?? browserFallback;
