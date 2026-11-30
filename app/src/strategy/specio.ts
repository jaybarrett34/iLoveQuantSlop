/** YAML <-> StrategySpec with the same light checks the backend applies first. */

import { Document, parse, visit } from "yaml";
import type { StrategySpec } from "../api/types";

export class SpecError extends Error {}

export function parseSpec(text: string): StrategySpec {
  let raw: unknown;
  try {
    raw = parse(text);
  } catch (err) {
    throw new SpecError(`YAML does not parse: ${(err as Error).message.split("\n")[0]}`);
  }
  if (!raw || typeof raw !== "object") throw new SpecError("YAML must be a mapping");
  const s = raw as StrategySpec;
  if (typeof s.name !== "string" || !/^[a-z0-9_]{2,48}$/.test(s.name)) {
    throw new SpecError("name must be 2 to 48 lowercase letters, digits or underscores");
  }
  if (typeof s.description !== "string" || !s.description)
    throw new SpecError("description is required");
  if (!s.entry || typeof s.entry.when !== "string") throw new SpecError("entry.when is required");
  return s;
}

/**
 * YAML text for a spec. Clock strings such as 14:45 are quoted: a YAML 1.1 reader
 * (PyYAML) would otherwise read them as base-60 integers.
 */
export function toYaml(spec: StrategySpec): string {
  const doc = new Document(spec);
  visit(doc, {
    Scalar(_key, node) {
      if (typeof node.value === "string" && /^\d{1,2}:\d{2}(:\d{2})?$/.test(node.value)) {
        node.type = "QUOTE_SINGLE";
      }
    },
  });
  return doc.toString({ lineWidth: 100 });
}
