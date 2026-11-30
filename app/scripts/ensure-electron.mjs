#!/usr/bin/env node
/**
 * Make sure the Electron binary is unpacked after `npm ci`.
 *
 * Why: on newer Node versions Electron's own install step can download the zip
 * but extract only one file, exiting 0. The app then fails to start with a
 * missing-binary error. This script checks for path.txt and, if it is missing,
 * runs the official installer and falls back to unpacking the cached zip with
 * the system unzip tool (ditto on macOS, unzip elsewhere).
 */
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { homedir, platform, tmpdir } from "node:os";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);

/** Folder of the installed electron package, or null when it is not installed. */
function electronDir() {
  try {
    return dirname(require.resolve("electron/package.json"));
  } catch {
    return null;
  }
}

/** Relative path to the executable inside dist/, per platform. */
function binaryPath() {
  if (platform() === "darwin") return "Electron.app/Contents/MacOS/Electron";
  if (platform() === "win32") return "electron.exe";
  return "electron";
}

/** Newest cached Electron zip for this version and platform, or null. */
function findCachedZip(version) {
  const name = `electron-v${version}-${platform()}-${process.arch}.zip`;
  const roots = [
    process.env.electron_config_cache,
    join(tmpdir(), "ilqs_ecache"),
    join(homedir(), "Library", "Caches", "electron"),
    join(homedir(), ".cache", "electron"),
  ].filter(Boolean);
  for (const root of roots) {
    if (!existsSync(root)) continue;
    for (const sub of readdirSync(root)) {
      const candidate = join(root, sub, name);
      if (existsSync(candidate)) return candidate;
    }
    if (existsSync(join(root, name))) return join(root, name);
  }
  return null;
}

function main() {
  const dir = electronDir();
  if (!dir) return;
  const pathTxt = join(dir, "path.txt");
  const bin = join(dir, "dist", binaryPath());
  if (existsSync(pathTxt) && existsSync(bin)) return;

  try {
    execFileSync(process.execPath, [join(dir, "install.js")], { stdio: "inherit" });
  } catch {
    // fall through to the manual unpack below
  }
  if (existsSync(pathTxt) && existsSync(bin)) return;

  const { version } = require("electron/package.json");
  const zip = findCachedZip(version);
  if (!zip) {
    console.error("ensure-electron: Electron binary missing and no cached zip found.");
    process.exitCode = 1;
    return;
  }
  const dist = join(dir, "dist");
  if (platform() === "darwin") execFileSync("ditto", ["-x", "-k", zip, dist]);
  else execFileSync("unzip", ["-o", "-q", zip, "-d", dist]);
  writeFileSync(pathTxt, binaryPath());
  console.error(`ensure-electron: unpacked ${zip}`);
}

main();
