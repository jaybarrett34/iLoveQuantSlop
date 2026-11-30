/**
 * Labels tab, built for a non-technical rater. Two sub-tabs:
 *
 * - Review scores: one trade review on the left, five 1 to 5 scales on the right with the
 *   rubric anchors from the API, a note, Save and next, and progress.
 * - Research questions: question text plus a checkbox list of research notes.
 *
 * Every save writes one row through POST /labels/{set}; Export writes the summary file.
 */

import type { Ctx } from "../app/context";
import type { NoteRef, ReviewToScore, RubricDimension, ScoreKey } from "../api/types";
import { button, h, replace } from "../lib/dom";
import { words } from "../lib/format";

export const SCORE_KEYS: readonly ScoreKey[] = [
  "setup_read",
  "execution",
  "rule_adherence",
  "lesson_quality",
  "overall",
];

const DEFAULT_TITLES: Record<ScoreKey, string> = {
  setup_read: "Setup read",
  execution: "Execution",
  rule_adherence: "Rule adherence",
  lesson_quality: "Lesson quality",
  overall: "Overall",
};

export const TARGET = 20;
const RATER_KEY = "ilqs.rater";

/** One 1 to 5 scale as a radio group, with the rubric question and anchors beside it. */
class Scale {
  readonly el: HTMLElement;
  private readonly radios: HTMLButtonElement[] = [];
  value: number | null = null;

  constructor(dim: RubricDimension) {
    const group = h("div", { class: "scale-opts", role: "radiogroup", aria: { label: dim.title } });
    for (let v = 1; v <= 5; v++) {
      const r = h("button", {
        class: "scale-opt",
        role: "radio",
        text: String(v),
        attrs: { type: "button" },
        aria: { checked: "false", label: `${dim.title} ${v}` },
      });
      r.addEventListener("click", () => this.set(v));
      this.radios.push(r);
      group.appendChild(r);
    }
    const anchors = Object.entries(dim.anchors)
      .sort(([a], [b]) => Number(a) - Number(b))
      .map(([lv, text]) =>
        h("li", {}, h("span", { class: "anchor-lv mono", text: lv }), h("span", { text })),
      );
    this.el = h(
      "fieldset",
      { class: "scale" },
      h("legend", { class: "scale-title", text: dim.title }),
      dim.question ? h("p", { class: "scale-q muted", text: dim.question }) : null,
      group,
      anchors.length ? h("ul", { class: "anchors" }, ...anchors) : null,
    );
  }

  set(v: number | null): void {
    this.value = v;
    this.radios.forEach((r, i) => r.setAttribute("aria-checked", String(i + 1 === v)));
  }
}

function factRow(label: string, value: string): HTMLElement {
  return h(
    "div",
    { class: "kv" },
    h("span", { class: "kv-k", text: label }),
    h("span", { class: "kv-v mono", text: value }),
  );
}

function section(title: string, body: string): HTMLElement {
  return h(
    "div",
    { class: "review-sec" },
    h("h4", { class: "review-h", text: title }),
    h("p", { text: body || "None given." }),
  );
}

class ReviewScoresTab {
  readonly el: HTMLElement;
  private readonly review: HTMLElement;
  private readonly scalesHost: HTMLElement;
  private readonly note: HTMLTextAreaElement;
  private readonly progress: HTMLElement;
  private readonly msg: HTMLElement;
  private readonly saveBtn: HTMLButtonElement;
  private scales = new Map<ScoreKey, Scale>();
  private queue: ReviewToScore[] = [];
  private scored = new Set<string>();
  private index = 0;

  constructor(
    private readonly ctx: Ctx,
    private readonly rater: () => string,
  ) {
    this.review = h("div", { class: "review", aria: { label: "Trade review" } });
    this.scalesHost = h("div", { class: "scales" });
    this.note = h("textarea", {
      class: "input",
      attrs: { rows: 3, placeholder: "Optional: anything the scores do not capture" },
      aria: { label: "Note" },
    });
    this.progress = h("span", {
      class: "mono progress",
      role: "status",
      aria: { label: "Progress" },
    });
    this.msg = h("div", { class: "form-msg", role: "status" });
    this.saveBtn = button("Save and next", () => void this.save(), "primary");
    this.el = h(
      "div",
      { class: "labels-split" },
      h(
        "section",
        { class: "panel labels-left", data: { panel: "review" }, aria: { label: "Review" } },
        h(
          "div",
          { class: "panel-head" },
          h("span", { class: "panel-title", text: "Review" }),
          this.progress,
        ),
        this.review,
      ),
      h(
        "section",
        { class: "panel labels-right", data: { panel: "scores" }, aria: { label: "Scores" } },
        h("div", { class: "panel-head" }, h("span", { class: "panel-title", text: "Your scores" })),
        h(
          "div",
          { class: "scores-body" },
          this.scalesHost,
          h("label", { class: "field" }, h("span", { text: "Note" }), this.note),
        ),
        h(
          "div",
          { class: "scores-foot" },
          button("Skip", () => this.move(1), "ghost"),
          this.saveBtn,
          this.msg,
        ),
      ),
    );
  }

  async load(): Promise<void> {
    const [rubric, queue, rows] = await Promise.all([
      this.ctx.api.rubric(),
      this.ctx.api.reviewQueue(),
      this.ctx.api.labels("review_scores"),
    ]);
    const dims: RubricDimension[] =
      rubric?.dimensions ??
      SCORE_KEYS.map((k) => ({ key: k, title: DEFAULT_TITLES[k], question: "", anchors: {} }));
    this.scales = new Map(dims.map((d) => [d.key, new Scale(d)]));
    replace(
      this.scalesHost,
      rubric
        ? null
        : h("p", {
            class: "form-error",
            text: "Rubric anchors are not available from this backend.",
          }),
      ...[...this.scales.values()].map((s) => s.el),
    );
    this.queue = queue ?? [];
    this.scored = new Set(rows.rows.map((r) => r.review_id ?? r.id ?? "").filter(Boolean));
    const firstOpen = this.queue.findIndex((q) => !this.scored.has(q.review_id));
    this.index = firstOpen >= 0 ? firstOpen : 0;
    this.show();
  }

  private get current(): ReviewToScore | undefined {
    return this.queue[this.index];
  }

  private move(step: number): void {
    if (!this.queue.length) return;
    this.index = (this.index + step + this.queue.length) % this.queue.length;
    this.show();
  }

  private show(): void {
    const n = this.scored.size;
    this.progress.textContent = `${n} of ${Math.max(TARGET, this.queue.length)} scored`;
    for (const s of this.scales.values()) s.set(null);
    this.note.value = "";
    const q = this.current;
    this.saveBtn.disabled = !q;
    if (!q) {
      replace(
        this.review,
        h("p", { class: "muted", text: "No reviews are waiting to be scored." }),
      );
      return;
    }
    const t = q.trade;
    const facts = Object.entries(t).map(([k, v]) =>
      factRow(words(k), v === null ? "--" : typeof v === "string" ? words(v) : String(v)),
    );
    const r = q.review;
    replace(
      this.review,
      h(
        "div",
        { class: "review-top" },
        h("span", { class: "card-title", text: `Review ${q.review_id}` }),
        this.scored.has(q.review_id)
          ? h("span", { class: "tag tag-outline", text: "Scored" })
          : null,
        q.produced_by ? h("span", { class: "muted", text: `by ${q.produced_by}` }) : null,
      ),
      h("div", { class: "kv-grid review-facts" }, ...facts),
      section("Setup", r.setup),
      section("Execution", r.execution),
      section("Mistakes", r.mistakes),
      section("Rule violations", (r.rule_violations ?? []).join("; ")),
      section("Lesson", r.lesson),
    );
  }

  private async save(): Promise<void> {
    const q = this.current;
    if (!q) return;
    const missing = SCORE_KEYS.filter((k) => this.scales.get(k)?.value == null);
    if (missing.length) {
      this.msg.textContent = `Pick a score for: ${missing.map((k) => DEFAULT_TITLES[k]).join(", ")}.`;
      return;
    }
    const row: Record<string, string | number> = {
      id: q.review_id,
      review_id: q.review_id,
      rater: this.rater(),
      note: this.note.value.replace(/\s+/g, " ").trim(),
    };
    for (const k of SCORE_KEYS) row[k] = this.scales.get(k)?.value ?? 0;
    try {
      await this.ctx.api.saveLabel("review_scores", row);
      this.scored.add(q.review_id);
      this.msg.textContent = `Saved ${q.review_id}`;
      this.move(1);
    } catch (err) {
      this.msg.textContent = `Not saved: ${(err as Error).message}`;
    }
  }
}

class ResearchQuestionsTab {
  readonly el: HTMLElement;
  private readonly question: HTMLTextAreaElement;
  private readonly notesHost: HTMLElement;
  private readonly progress: HTMLElement;
  private readonly msg: HTMLElement;
  private readonly saved: HTMLElement;
  private ids: string[] = [];

  constructor(
    private readonly ctx: Ctx,
    private readonly rater: () => string,
  ) {
    this.question = h("textarea", {
      class: "input",
      attrs: { rows: 3, placeholder: "A question a trader would ask the research notes" },
      aria: { label: "Question" },
    });
    this.notesHost = h("div", {
      class: "notes-list",
      role: "group",
      aria: { label: "Relevant notes" },
    });
    this.progress = h("span", {
      class: "mono progress",
      role: "status",
      aria: { label: "Question progress" },
    });
    this.msg = h("div", { class: "form-msg", role: "status" });
    this.saved = h("ol", { class: "saved-qs", aria: { label: "Saved questions" } });
    this.el = h(
      "div",
      { class: "labels-split" },
      h(
        "section",
        { class: "panel labels-left", data: { panel: "question" }, aria: { label: "Question" } },
        h(
          "div",
          { class: "panel-head" },
          h("span", { class: "panel-title", text: "Question" }),
          this.progress,
        ),
        h(
          "div",
          { class: "q-body" },
          h("label", { class: "field" }, h("span", { text: "Question text" }), this.question),
          h("h4", { class: "review-h", text: "Saved" }),
          this.saved,
        ),
        h(
          "div",
          { class: "scores-foot" },
          button("Save question", () => void this.save(), "primary"),
          this.msg,
        ),
      ),
      h(
        "section",
        { class: "panel labels-right", data: { panel: "notes" }, aria: { label: "Notes" } },
        h(
          "div",
          { class: "panel-head" },
          h("span", { class: "panel-title", text: "Notes that answer it" }),
        ),
        this.notesHost,
      ),
    );
  }

  async load(): Promise<void> {
    const [notes, rows] = await Promise.all([
      this.ctx.api.notes(),
      this.ctx.api.labels("rag_questions"),
    ]);
    this.renderNotes(notes);
    this.ids = rows.rows.map((r) => r.question_id ?? r.id ?? "").filter(Boolean);
    replace(this.saved, ...rows.rows.map((r) => h("li", { text: r.question ?? "" })));
    this.progressText();
  }

  private renderNotes(notes: NoteRef[] | null): void {
    if (!notes) {
      replace(
        this.notesHost,
        h("p", { class: "form-error", text: "The note list is not available from this backend." }),
      );
      return;
    }
    replace(
      this.notesHost,
      ...notes.map((n) =>
        h(
          "label",
          { class: "note-check" },
          h("input", { attrs: { type: "checkbox", value: n.id } }),
          h("span", { text: n.title.replace(/\s*\u2014\s*/g, ": ") }),
          h("span", { class: "muted mono", text: n.id }),
        ),
      ),
    );
  }

  private progressText(): void {
    this.progress.textContent = `${this.ids.length} of ${TARGET} written`;
  }

  private nextId(): string {
    let i = this.ids.length + 1;
    const fmt = (n: number) => `q${String(n).padStart(3, "0")}`;
    while (this.ids.includes(fmt(i))) i++;
    return fmt(i);
  }

  private async save(): Promise<void> {
    const text = this.question.value.replace(/\s+/g, " ").trim();
    const picked = [...this.notesHost.querySelectorAll<HTMLInputElement>("input:checked")].map(
      (c) => c.value,
    );
    if (text.length < 10) {
      this.msg.textContent = "Write a question of at least 10 characters.";
      return;
    }
    if (!picked.length) {
      this.msg.textContent = "Tick at least one note.";
      return;
    }
    const id = this.nextId();
    try {
      await this.ctx.api.saveLabel("rag_questions", {
        id,
        question_id: id,
        question: text,
        relevant_note_ids: picked.join(";"),
        rater: this.rater(),
      });
      this.ids.push(id);
      this.saved.appendChild(h("li", { text }));
      this.question.value = "";
      for (const c of this.notesHost.querySelectorAll<HTMLInputElement>("input:checked"))
        c.checked = false;
      this.msg.textContent = `Saved ${id}`;
      this.progressText();
    } catch (err) {
      this.msg.textContent = `Not saved: ${(err as Error).message}`;
    }
  }
}

export class LabelsView {
  readonly el: HTMLElement;
  private readonly raterInput: HTMLInputElement;

  constructor(private readonly ctx: Ctx) {
    this.raterInput = h("input", {
      class: "input rater",
      attrs: { value: localStorage.getItem(RATER_KEY) ?? "osamah", autocomplete: "off" },
      aria: { label: "Rater" },
    });
    this.raterInput.addEventListener("change", () => localStorage.setItem(RATER_KEY, this.rater()));
    const rater = () => this.rater();
    const scores = new ReviewScoresTab(ctx, rater);
    const questions = new ResearchQuestionsTab(ctx, rater);
    const panes = { scores: scores.el, questions: questions.el };
    const strip = h("div", { class: "subtabs", role: "tablist", aria: { label: "Label sets" } });
    const tabs = (
      [
        ["scores", "Review scores"],
        ["questions", "Research questions"],
      ] as const
    ).map(([id, label]) => {
      const b = h("button", {
        class: "tab",
        role: "tab",
        text: label,
        attrs: { type: "button" },
        aria: { selected: String(id === "scores") },
      });
      b.addEventListener("click", () => {
        for (const t of tabs) t.setAttribute("aria-selected", String(t === b));
        panes.scores.hidden = id !== "scores";
        panes.questions.hidden = id !== "questions";
      });
      strip.appendChild(b);
      return b;
    });
    panes.questions.hidden = true;

    this.el = h(
      "div",
      { class: "view-labels" },
      h(
        "div",
        { class: "view-head" },
        h("h2", { class: "view-title", text: "Labels" }),
        strip,
        h("span", { class: "spacer" }),
        h(
          "label",
          { class: "rater-field" },
          h("span", { class: "muted", text: "Rater" }),
          this.raterInput,
        ),
        button("Export", () => void this.exportAll(), "secondary"),
      ),
      h("div", { class: "labels-panes" }, scores.el, questions.el),
    );
    ctx.whenUp(() => {
      scores
        .load()
        .catch((err: Error) => ctx.toast(`Labels did not load: ${err.message}`, "error"));
      questions
        .load()
        .catch((err: Error) => ctx.toast(`Questions did not load: ${err.message}`, "error"));
    });
  }

  private rater(): string {
    return this.raterInput.value.trim().toLowerCase() || "rater";
  }

  private async exportAll(): Promise<void> {
    try {
      const res = await this.ctx.api.exportLabels();
      this.ctx.toast(
        res ? `Exported ${res.path}` : "This backend cannot export labels yet.",
        res ? "info" : "error",
      );
    } catch (err) {
      this.ctx.toast(`Export failed: ${(err as Error).message}`, "error");
    }
  }
}
