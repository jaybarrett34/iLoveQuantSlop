// Fails when src/api/types.ts drifts from the backend wire contract (src/api/contract.json,
// generated from src/ilqs/api/schemas.py by `python -m ilqs.api.contract`).
//
// Rules: every contract model has an exported interface of the same name with exactly its
// field names (inherited `extends` fields included), and every exported interface in
// types.ts is a contract model. Type aliases (unions, enums) are not checked.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const apiDir = path.join(here, "..", "src", "api");
const contract = JSON.parse(fs.readFileSync(path.join(apiDir, "contract.json"), "utf8")).models;
const source = fs.readFileSync(path.join(apiDir, "types.ts"), "utf8");

/** name -> {fields, parents} for every `export interface` (top-level members only). */
function parseInterfaces(text) {
  const out = new Map();
  const head = /export interface (\w+)(?:\s+extends\s+([\w\s,]+))?\s*\{/g;
  let m;
  while ((m = head.exec(text)) !== null) {
    let depth = 1;
    let i = head.lastIndex;
    const start = i;
    while (depth > 0 && i < text.length) {
      const ch = text[i++];
      if (ch === "{") depth++;
      else if (ch === "}") depth--;
    }
    const body = text.slice(start, i - 1);
    const fields = [];
    let level = 0;
    for (const line of body.split("\n")) {
      const member = level === 0 ? /^\s*(\w+)\??\s*:/.exec(line) : null;
      if (member) fields.push(member[1]);
      for (const ch of line) {
        if (ch === "{" || ch === "(" || ch === "[") level++;
        else if (ch === "}" || ch === ")" || ch === "]") level--;
      }
    }
    const parents = (m[2] ?? "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    out.set(m[1], { fields, parents });
  }
  return out;
}

const interfaces = parseInterfaces(source);

function fieldsOf(name, seen = new Set()) {
  const it = interfaces.get(name);
  if (!it || seen.has(name)) return [];
  seen.add(name);
  return [...it.parents.flatMap((p) => fieldsOf(p, seen)), ...it.fields];
}

const problems = [];
for (const [name, model] of Object.entries(contract)) {
  if (!interfaces.has(name)) {
    problems.push(`${name}: missing from types.ts (fields ${model.fields.join(", ")})`);
    continue;
  }
  const have = new Set(fieldsOf(name));
  const want = new Set(model.fields);
  const missing = [...want].filter((f) => !have.has(f));
  const extra = [...have].filter((f) => !want.has(f));
  if (missing.length) problems.push(`${name}: missing ${missing.join(", ")}`);
  if (extra.length) problems.push(`${name}: not in the contract: ${extra.join(", ")}`);
}
for (const name of interfaces.keys()) {
  if (!(name in contract)) problems.push(`${name}: interface is not a backend model`);
}

const checked = Object.keys(contract).length;
if (problems.length) {
  console.error(`contract check failed (${problems.length}):`);
  for (const p of problems) console.error(`  ${p}`);
  console.error("Fix src/api/types.ts, or regenerate contract.json: python -m ilqs.api.contract");
  process.exit(1);
}
console.info(`contract check: ${checked} models match src/api/types.ts`);
