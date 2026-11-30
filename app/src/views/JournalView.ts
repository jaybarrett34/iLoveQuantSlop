/** Journal tab: this session's orders, fills, trades, backtests and strategy changes. */

import type { Ctx, JournalEntry } from "../app/context";
import { h } from "../lib/dom";
import { ctDate, ctTime } from "../lib/format";

export class JournalView {
  readonly el: HTMLElement;
  private readonly list: HTMLElement;
  private readonly empty: HTMLElement;

  constructor(ctx: Ctx) {
    this.list = h("ol", { class: "journal", aria: { label: "Journal entries" } });
    this.empty = h("p", {
      class: "muted",
      text: "Nothing yet. Orders, fills, backtests and strategy saves appear here.",
    });
    this.el = h(
      "div",
      { class: "view-journal scroll-view" },
      h(
        "div",
        { class: "view-head" },
        h("h2", { class: "view-title", text: "Journal" }),
        h("span", { class: "muted", text: "This session, newest first. Times are CT." }),
      ),
      h(
        "section",
        { class: "panel", data: { panel: "journal" }, aria: { label: "Journal" } },
        this.empty,
        this.list,
      ),
    );
    ctx.bus.on("journal", (e) => this.add(e));
  }

  private add(e: JournalEntry): void {
    this.empty.hidden = true;
    this.list.prepend(
      h(
        "li",
        { class: "journal-row", data: { kind: e.kind } },
        h("span", { class: "mono muted", text: `${ctDate(e.ts)} ${ctTime(e.ts)}` }),
        h("span", { class: "tag tag-outline", text: e.kind }),
        h("span", { text: e.text }),
      ),
    );
  }
}
