/** Exposes the narrow window.ilqs bridge (see src/bridge.ts). No Node APIs reach the page. */

import { contextBridge, ipcRenderer } from "electron";
import type { IpcRendererEvent } from "electron";

function subscribe<T>(channel: string, fn: (v: T) => void): () => void {
  const handler = (_e: IpcRendererEvent, v: T) => fn(v);
  ipcRenderer.on(channel, handler);
  return () => ipcRenderer.removeListener(channel, handler);
}

contextBridge.exposeInMainWorld("ilqs", {
  config: () => ipcRenderer.invoke("ilqs:config"),
  backendStatus: () => ipcRenderer.invoke("ilqs:backend-status"),
  onBackendStatus: (fn: (s: unknown) => void) => subscribe("ilqs:backend-status", fn),
  restartBackend: () => ipcRenderer.invoke("ilqs:backend-restart"),
  openExternal: (url: string) => ipcRenderer.invoke("ilqs:open-external", url),
  openTerminal: (task: "projectx" | "claude-login") =>
    ipcRenderer.invoke("ilqs:open-terminal", task),
  onMenu: (fn: (item: string) => void) => subscribe("ilqs:menu", fn),
});
