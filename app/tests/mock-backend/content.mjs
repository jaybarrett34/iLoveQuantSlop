/**
 * Fixed content for the mock backend: the rubric (parsed from the repo's rubric.md when
 * present), research note titles, a small review queue and one sample results document.
 */

import fs from "node:fs";
import path from "node:path";

const FALLBACK_RUBRIC = `## setup_read
Title: Setup read
Question: Does the review read the setup correctly?
- 1: Missing or hindsight.
- 3: Names the setup, vague.
- 5: Specific and correct.
## execution
Title: Execution
Question: Is the execution account right?
- 1: Wrong facts.
- 3: Right facts, general judgment.
- 5: Right facts, specific judgment.
## rule_adherence
Title: Rule adherence
Question: Does it find every violation?
- 1: Misses a clear violation.
- 3: Finds the main ones.
- 5: Finds all, invents none.
## lesson_quality
Title: Lesson quality
Question: Is the lesson useful?
- 1: Generic.
- 3: Specific but untestable.
- 5: Specific and testable.
## overall
Title: Overall
Question: Would you trust this review?
- 1: No.
- 3: Partly.
- 5: Yes.
`;

/** Same parse as ilqs.labels.rubric: ## key, Title:, Question:, - N: anchors. */
export function parseRubric(text) {
  const parts = text.split(/^## /m).slice(1);
  const dims = [];
  for (const part of parts) {
    const key = part.split("\n", 1)[0].trim();
    if (!/^[a-z_]+$/.test(key)) continue;
    const title = /^Title: (.+)$/m.exec(part)?.[1]?.trim();
    const question = /^Question: (.+)$/m.exec(part)?.[1]?.trim() ?? "";
    const anchors = {};
    for (const m of part.matchAll(/^- ([1-5]): (.+)$/gm)) anchors[m[1]] = m[2].trim();
    if (title) dims.push({ key, title, fields: [key], question, anchors });
  }
  return { dimensions: dims };
}

export function loadRubric(repo) {
  const p = path.join(repo, "src", "ilqs", "labels", "rubric.md");
  return parseRubric(fs.existsSync(p) ? fs.readFileSync(p, "utf8") : FALLBACK_RUBRIC);
}

export function loadNotes(repo) {
  const dir = path.join(repo, "corpus", "notes");
  if (!fs.existsSync(dir)) {
    return [
      { id: "82-the-15m-lean", title: "The 15m lean" },
      { id: "88-the-cost-was-too-high", title: "The cost was too high" },
    ];
  }
  return fs
    .readdirSync(dir)
    .filter((f) => f.endsWith(".md"))
    .sort()
    .slice(0, 40)
    .map((f) => {
      const first = fs
        .readFileSync(path.join(dir, f), "utf8")
        .split("\n")
        .find((l) => l.startsWith("# "));
      return { id: f.slice(0, -3), title: first ? first.slice(2).trim() : f.slice(0, -3) };
    });
}

export const REVIEW_QUEUE = [1, 2, 3].map((i) => ({
  review_id: `r00${i}`,
  review: {
    trade_id: `t00${i}`,
    setup: "Pullback to the EMA 20 in an uptrend, after the opening range high held as support.",
    execution: "Limit filled one tick below the signal close. Stop 1.5 ATR under entry, target 2R.",
    mistakes: i === 2 ? "Entered two minutes before a scheduled data release." : "None found.",
    rule_violations: i === 2 ? ["entry inside the news blackout"] : [],
    lesson: "Wait for the bar to close back above the EMA before placing the limit.",
    self_scores: null,
  },
  trade: {
    side: i === 2 ? "sell" : "buy",
    entry_price: 21004.25 + i,
    entry_ct: `09:4${i}`,
    exit_price: 20994.25 + i * 3,
    exit_ct: `09:5${i}`,
    exit_reason: i === 1 ? "stop_loss" : "take_profit",
    pnl_ticks: i === 1 ? -42.77 : 37.23,
  },
  produced_by: "fake/fake-1",
}));

/** A results document in the eval runner's shape (src/ilqs/eval/panels.py). */
export const SAMPLE_RESULTS = {
  name: "smoke",
  run_id: "mock-smoke",
  generated_at: "2026-11-30T12:00:00Z",
  provider: "fake",
  model: "fake-1",
  alpha: 0.05,
  n_windows: 200,
  title: "Smoke run",
  caption: "Fake provider, for checking the pipeline only.",
  tests: [
    {
      name: "net_skill",
      title: "Net skill against a coin",
      question: "Does the call beat a coin flip after costs?",
      headline: "Hit rate 51.0% (n=200), not better than a coin",
      status: "ok",
      n: 200,
      estimate: 0.51,
      ci: [0.44, 0.58],
      p_value: 0.39,
      p_holm: 0.97,
      caption:
        "On 200 directional calls the hit rate was 51.0%. A coin would land inside this interval, so there is no evidence of skill.",
      metrics: [{ label: "Hit rate", value: 51.0, unit: "%", ci: [44.1, 57.9], n: 200 }],
      chart: null,
      charts: [],
    },
    {
      name: "calibration",
      title: "Calibration",
      question: "When the model says 70%, is it right 70% of the time?",
      headline: "Pending",
      status: "pending",
      n: 0,
      estimate: null,
      ci: null,
      p_value: null,
      p_holm: null,
      caption: "Not run in this configuration.",
      metrics: [],
      chart: null,
      charts: [],
    },
  ],
};
