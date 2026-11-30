/**
 * File-backed stores for the mock backend, all inside one data folder:
 * strategies/*.yml, labels/*.csv (sorted by id, LF), results/*.json, cache/models.json.
 */

import fs from "node:fs";
import path from "node:path";
import { parse, stringify } from "yaml";

const NAME = /^[a-z0-9_]{1,64}$/;

export class HttpError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function safeName(name, what) {
  if (!NAME.test(name)) throw new HttpError(400, "E_DATA_INVALID", `bad ${what} name`);
  return name;
}

export class StrategyStore {
  constructor(dir) {
    this.dir = dir;
    fs.mkdirSync(dir, { recursive: true });
  }
  list() {
    return fs
      .readdirSync(this.dir)
      .filter((f) => f.endsWith(".yml"))
      .sort()
      .map((f) => parse(fs.readFileSync(path.join(this.dir, f), "utf8")));
  }
  get(name) {
    const p = path.join(this.dir, `${safeName(name, "strategy")}.yml`);
    if (!fs.existsSync(p)) throw new HttpError(404, "E_DATA_MISSING", `no strategy ${name}`);
    return parse(fs.readFileSync(p, "utf8"));
  }
  validate(spec) {
    if (!spec || typeof spec !== "object")
      throw new HttpError(422, "E_STRATEGY_INVALID", "spec must be a mapping");
    if (!/^[a-z0-9_]{2,48}$/.test(spec.name ?? ""))
      throw new HttpError(422, "E_STRATEGY_INVALID", "bad name");
    if (!spec.description)
      throw new HttpError(422, "E_STRATEGY_INVALID", "description is required");
    if (!spec.entry || typeof spec.entry.when !== "string")
      throw new HttpError(422, "E_STRATEGY_INVALID", "entry.when is required");
    return spec;
  }
  toYaml(spec) {
    return stringify(spec, { lineWidth: 100 });
  }
  fromYaml(text) {
    try {
      return this.validate(parse(text));
    } catch (e) {
      if (e instanceof HttpError) throw e;
      throw new HttpError(422, "E_STRATEGY_INVALID", `yaml: ${e.message}`);
    }
  }
  save(spec) {
    const p = path.join(this.dir, `${spec.name}.yml`);
    fs.writeFileSync(p, this.toYaml(spec));
    return `strategies/${spec.name}.yml`;
  }
}

function csvCell(v) {
  const s = String(v ?? "");
  return /[",\n]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
}

function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = "";
  let q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) {
      if (ch === '"' && text[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (ch === '"') q = false;
      else cell += ch;
    } else if (ch === '"') q = true;
    else if (ch === ",") {
      row.push(cell);
      cell = "";
    } else if (ch === "\n") {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
    } else cell += ch;
  }
  if (cell || row.length) {
    row.push(cell);
    rows.push(row);
  }
  return rows;
}

export class LabelsStore {
  constructor(dir) {
    this.dir = dir;
    fs.mkdirSync(dir, { recursive: true });
  }
  file(name) {
    return path.join(this.dir, `${safeName(name, "label set")}.csv`);
  }
  read(name) {
    const p = this.file(name);
    if (!fs.existsSync(p)) return [];
    const [header, ...rows] = parseCsv(fs.readFileSync(p, "utf8"));
    if (!header) return [];
    return rows.map((r) => Object.fromEntries(header.map((h, i) => [h, r[i] ?? ""])));
  }
  save(name, row) {
    const clean = Object.fromEntries(
      Object.entries(row).map(([k, v]) => [k, v == null ? "" : String(v)]),
    );
    if (!clean.id) throw new HttpError(422, "E_DATA_INVALID", "label row needs an id");
    const byId = new Map(this.read(name).map((r) => [r.id, r]));
    byId.set(clean.id, {
      ...(byId.get(clean.id) ?? {}),
      ...clean,
      saved_at: new Date().toISOString(),
    });
    const header = ["id"];
    for (const r of byId.values())
      for (const k of Object.keys(r)) if (!header.includes(k)) header.push(k);
    const rows = [...byId.values()].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    const text = [header, ...rows.map((r) => header.map((h) => r[h] ?? ""))]
      .map((cells) => cells.map(csvCell).join(","))
      .join("\n");
    fs.writeFileSync(this.file(name), `${text}\n`);
    return byId.size;
  }
}

export class ResultsStore {
  constructor(dir) {
    this.dir = dir;
    fs.mkdirSync(dir, { recursive: true });
  }
  names() {
    return fs
      .readdirSync(this.dir)
      .filter((f) => f.endsWith(".json"))
      .map((f) => f.slice(0, -5))
      .sort();
  }
  get(name) {
    const p = path.join(this.dir, `${safeName(name, "result")}.json`);
    if (!fs.existsSync(p)) throw new HttpError(404, "E_DATA_MISSING", "no such result");
    return JSON.parse(fs.readFileSync(p, "utf8"));
  }
  write(name, doc) {
    const p = path.join(this.dir, `${name}.json`);
    fs.writeFileSync(p, `${JSON.stringify(doc, null, 2)}\n`);
    return `results/${name}.json`;
  }
}

export class ModelRegistry {
  constructor(file) {
    this.file = file;
    const entry = (name, kind, model, available) => ({
      name,
      kind,
      model,
      base_url: null,
      available,
      builtin: true,
      detail: "",
    });
    this.builtins = [
      entry("claude", "claude", "claude-opus-5-5", true),
      entry("gemini", "gemini", "gemini-flash", false),
    ];
    this.active = "claude";
  }
  added() {
    return fs.existsSync(this.file) ? JSON.parse(fs.readFileSync(this.file, "utf8")) : [];
  }
  list() {
    return [...this.builtins, ...this.added()];
  }
  /** ModelSettings for GET/POST /settings/models. */
  settings(offline) {
    return { models: this.list(), active: this.active, offline };
  }
  /** Apply a ModelSettingsUpdate's add and active fields. */
  update(u) {
    if (u.add) this.add(u.add);
    if (u.active != null) {
      if (!this.list().some((m) => m.name === u.active))
        throw new HttpError(400, "E_CONFIG", "unknown model");
      this.active = u.active;
    }
  }
  add({ name, base_url, model }) {
    safeName(name, "model");
    if (!/^https?:\/\//.test(base_url ?? ""))
      throw new HttpError(422, "E_CONFIG", "base_url must be http(s)");
    if (!model) throw new HttpError(422, "E_CONFIG", "model is required");
    if (this.builtins.some((b) => b.name === name))
      throw new HttpError(422, "E_CONFIG", "name is taken by a built-in model");
    const entry = {
      name,
      kind: "openai_compat",
      model,
      base_url: base_url.replace(/\/$/, ""),
      available: true,
      builtin: false,
      detail: "",
    };
    const list = [...this.added().filter((m) => m.name !== name), entry];
    fs.mkdirSync(path.dirname(this.file), { recursive: true });
    fs.writeFileSync(this.file, `${JSON.stringify(list, null, 2)}\n`);
    return entry;
  }
}
