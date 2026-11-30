/**
 * Results tab: one panel per results/<name>.json, each with a "What this means" caption.
 *
 * Files from the eval runner carry a `headline` list (the five tests, Holm-corrected);
 * other files are shown as their top-level numbers. Captions come from the file's own
 * `interpretation` text, which the backend writes from fixed templates.
 */

import type { Ctx } from "../app/context";
import type { ResultJson } from "../api/types";
import { button, h, replace } from "../lib/dom";

const TITLES: Record<string, string> = {
  net_skill: "Net skill after costs",
  calibration: "Calibration",
  self_consistency: "Self-consistency",
  framing: "Framing robustness",
  contamination: "Contamination",
  labels_summary: "Human labels",
  agreement: "Judge and human agreement",
  rag: "Retrieval",
};

export function titleFor(name: string, doc: ResultJson): string {
  if (typeof doc.title === "string") return doc.title;
  return TITLES[name] ?? name.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
}

function fmtNum(v: number): string {
  if (Number.isInteger(v)) return String(v);
  return Math.abs(v) < 1 ? v.toFixed(3) : v.toFixed(2);
}

function fmtP(v: number | null): string {
  return v === null ? "not run" : v < 0.001 ? "below 0.001" : v.toFixed(3);
}

/** One row of an ExperimentResults `headline` list (results/*.json written by the eval runner). */
interface HeadlineTest {
  test: string;
  null_hypothesis: string;
  n: number;
  p_value: number | null;
  p_holm: number | null;
  reject: boolean | null;
  interpretation: string;
}

function isHeadline(v: unknown): v is HeadlineTest[] {
  return Array.isArray(v) && v.every((x) => x && typeof x === "object" && "test" in x);
}

/** The caption: the file's own interpretation, else a plain statement that it has none. */
export function meaningOf(doc: ResultJson): string {
  for (const key of ["interpretation", "caption", "summary"]) {
    const v = doc[key];
    if (typeof v === "string" && v.trim()) return v;
  }
  if (isHeadline(doc.headline)) {
    const lines = doc.headline.map((t) => t.interpretation).filter(Boolean);
    if (lines.length) return lines.join(" ");
  }
  return "This file has no written interpretation yet. The numbers above are as computed.";
}

/** Scalar facts worth showing: top-level numbers, plus estimate fields one level down. */
export function facts(doc: ResultJson, limit = 10): [string, string][] {
  const out: [string, string][] = [];
  const skip = new Set([
    "interpretation",
    "caption",
    "summary",
    "title",
    "config",
    "headline",
    "tests",
  ]);
  for (const [k, v] of Object.entries(doc)) {
    if (out.length >= limit || skip.has(k)) continue;
    const label = k.replaceAll("_", " ");
    if (typeof v === "number") out.push([label, fmtNum(v)]);
    else if (typeof v === "boolean") out.push([label, v ? "yes" : "no"]);
    else if (typeof v === "string" && v.length <= 60) out.push([label, v]);
    else if (v && typeof v === "object" && !Array.isArray(v)) {
      const o = v as Record<string, unknown>;
      if (typeof o.estimate === "number") {
        const ci =
          typeof o.ci_low === "number" && typeof o.ci_high === "number"
            ? `, 95% CI ${fmtNum(o.ci_low)} to ${fmtNum(o.ci_high)}`
            : "";
        const n = typeof o.n === "number" ? `, n=${o.n}` : "";
        out.push([label, `${fmtNum(o.estimate)}${ci}${n}`]);
      }
    }
  }
  return out;
}

function headlineList(tests: HeadlineTest[]): HTMLElement {
  return h(
    "ul",
    { class: "headline", aria: { label: "Headline tests" } },
    ...tests.map((t) =>
      h(
        "li",
        { class: "headline-row", data: { reject: String(t.reject) } },
        h("span", { class: "headline-name", text: TITLES[t.test] ?? t.test }),
        h("span", {
          class: "mono",
          text: `n=${t.n}  p ${fmtP(t.p_value)}  Holm ${fmtP(t.p_holm)}`,
        }),
        h("span", {
          class: "headline-verdict",
          text: t.reject === null ? "Not run" : t.reject ? "Null rejected" : "Null kept",
        }),
      ),
    ),
  );
}

export function resultPanel(name: string, doc: ResultJson): HTMLElement {
  const title = titleFor(name, doc);
  const list = facts(doc);
  return h(
    "section",
    { class: "panel result", data: { panel: `result-${name}` }, aria: { label: title } },
    h("div", { class: "panel-head" }, h("h3", { class: "panel-title", text: title })),
    isHeadline(doc.headline) ? headlineList(doc.headline) : null,
    list.length
      ? h(
          "dl",
          { class: "metrics" },
          ...list.map(([k, v]) =>
            h(
              "div",
              { class: "metric" },
              h("dt", { class: "metric-k", text: k }),
              h("dd", { class: "metric-v mono", text: v }),
            ),
          ),
        )
      : null,
    h(
      "div",
      { class: "meaning" },
      h("div", { class: "card-kicker", text: "What this means" }),
      h("p", { text: meaningOf(doc) }),
    ),
  );
}

/** One test panel inside an eval results document (src/ilqs/eval/panels.py). */
export interface TestPanel {
  name: string;
  title: string;
  question?: string;
  headline?: string;
  status?: "ok" | "pending" | "error";
  n?: number | null;
  estimate?: number | null;
  ci?: [number, number] | null;
  p_value?: number | null;
  p_holm?: number | null;
  caption?: string;
  metrics?: {
    label: string;
    value: number | string | null;
    unit?: string | null;
    ci?: [number, number] | null;
    n?: number | null;
  }[];
}

function isPanels(v: unknown): v is TestPanel[] {
  return (
    Array.isArray(v) && v.every((x) => x && typeof x === "object" && "title" in x && "name" in x)
  );
}

/** A percentage: whole numbers as is, others to one decimal ("51%", "44.1%"). */
function fmtPct(v: number): string {
  return `${Number.isInteger(v) ? v : v.toFixed(1)}%`;
}

/** "51%, 95% CI 44.1% to 57.9%, n=200": the unit goes on the value and on both CI ends. */
export function metricText(m: NonNullable<TestPanel["metrics"]>[number]): string {
  const isPct = m.unit === "%";
  const unit = m.unit && !isPct ? ` ${m.unit}` : "";
  const fmt = (x: number) => (isPct ? fmtPct(x) : `${fmtNum(x)}${unit}`);
  const v = m.value === null ? "--" : typeof m.value === "number" ? fmt(m.value) : m.value;
  const ci = m.ci ? `, 95% CI ${fmt(m.ci[0])} to ${fmt(m.ci[1])}` : "";
  const n = m.n != null ? `, n=${m.n}` : "";
  return `${v}${ci}${n}`;
}

/** A test panel: title, question, headline, metrics and the "What this means" caption. */
export function testPanel(run: string, t: TestPanel): HTMLElement {
  const rows: [string, string][] = (t.metrics ?? []).map((m) => [m.label, metricText(m)]);
  if (t.p_value !== undefined) rows.push(["p value", fmtP(t.p_value ?? null)]);
  if (t.p_holm !== undefined) rows.push(["Holm p", fmtP(t.p_holm ?? null)]);
  return h(
    "section",
    { class: "panel result", data: { panel: `result-${run}-${t.name}` }, aria: { label: t.title } },
    h(
      "div",
      { class: "panel-head" },
      h("h3", { class: "panel-title", text: t.title }),
      t.status && t.status !== "ok"
        ? h("span", { class: "tag tag-outline", text: t.status })
        : null,
    ),
    t.question ? h("p", { class: "result-q muted", text: t.question }) : null,
    t.headline ? h("p", { class: "result-headline", text: t.headline }) : null,
    rows.length
      ? h(
          "dl",
          { class: "metrics" },
          ...rows.map(([k, v]) =>
            h(
              "div",
              { class: "metric" },
              h("dt", { class: "metric-k", text: k }),
              h("dd", { class: "metric-v mono", text: v }),
            ),
          ),
        )
      : null,
    h(
      "div",
      { class: "meaning" },
      h("div", { class: "card-kicker", text: "What this means" }),
      h("p", { text: t.caption || "No written interpretation yet." }),
    ),
  );
}

/** Panels for one results file: one per test when it has `tests`, else one for the file. */
export function panelsFor(name: string, doc: ResultJson): HTMLElement[] {
  if (isPanels(doc.tests)) return doc.tests.map((t) => testPanel(name, t));
  return [resultPanel(name, doc)];
}

/** What to run when there is nothing to show. */
function emptyState(): HTMLElement[] {
  return [
    h("h3", { class: "panel-title", text: "No results yet" }),
    h("p", {
      text: "Run an evaluation; each run writes results/<name>.json and its panels appear here.",
    }),
    h("code", { class: "mono", text: "ilqs eval run configs/smoke.yaml --provider fake" }),
    h("p", {
      text: "The smoke run is offline and takes seconds. Use configs/pilot.yaml or configs/full.yaml for real numbers.",
    }),
  ];
}

export class ResultsView {
  readonly el: HTMLElement;
  private readonly grid: HTMLElement;
  private readonly msg: HTMLElement;

  constructor(private readonly ctx: Ctx) {
    this.grid = h("div", { class: "results-grid" });
    this.msg = h("div", { class: "results-msg muted", role: "status" });
    this.el = h(
      "div",
      { class: "view-results scroll-view" },
      h(
        "div",
        { class: "view-head" },
        h("h2", { class: "view-title", text: "Results" }),
        h("span", {
          class: "muted view-sub",
          text: "Does the model beat a coin flip after costs, and is it calibrated, consistent, framing-robust and uncontaminated?",
        }),
        button("Refresh", () => void this.load(), "ghost"),
      ),
      this.msg,
      this.grid,
    );
    ctx.whenUp(() => void this.load());
  }

  async load(): Promise<void> {
    this.msg.textContent = "Loading results";
    try {
      const names = await this.ctx.api.resultNames();
      const docs = await Promise.all(names.map((n) => this.ctx.api.result(n)));
      const panels = names.flatMap((n, i) => panelsFor(n, docs[i] ?? {}));
      replace(this.grid, ...panels);
      this.grid.dataset.count = String(panels.length);
      replace(this.msg, ...(panels.length ? [] : emptyState()));
      this.msg.dataset.empty = String(!panels.length);
    } catch (err) {
      this.msg.textContent = `Could not load results: ${(err as Error).message}`;
    }
  }
}
