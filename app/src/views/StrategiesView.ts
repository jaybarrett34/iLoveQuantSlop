/** Strategies tab: saved specs, YAML editor with a live schematic, save, run a backtest. */

import type { Ctx } from "../app/context";
import type { StrategySpec, StrategySummary } from "../api/types";
import { button, h, replace } from "../lib/dom";
import { schematic } from "../strategy/schematic";
import { parseSpec, toYaml } from "../strategy/specio";

/** Starting point for "New strategy"; it goes through the same confirm window. */
export const TEMPLATE: StrategySpec = {
  name: "my_pullback",
  version: 1,
  description: "Buy a pullback to EMA 20 in an uptrend during RTH.",
  bar_minutes: 5,
  filters: ["ema20 > ema50", "minute_of_day >= 600"],
  entry: { when: "low <= ema20 and close > ema20", side: "buy", order: "limit", price: "ema20" },
  exit: { stop_atr_mult: 1.5, target_r: 2, flat_by_ct: "14:45" },
  qty: 1,
  max_trades_per_day: 3,
  conditions: { regime: "trend", volatility: "any", session: "rth", notes: "" },
  source: "user",
};

export class StrategiesView {
  readonly el: HTMLElement;
  private readonly list: HTMLElement;
  private readonly editor: HTMLTextAreaElement;
  private readonly sch: HTMLElement;
  private readonly msg: HTMLElement;
  private readonly title: HTMLElement;
  private items: StrategySummary[] = [];
  private selected: string | null = null;

  constructor(private readonly ctx: Ctx) {
    this.list = h("div", { class: "strat-list", role: "listbox", aria: { label: "Strategies" } });
    this.editor = h("textarea", {
      class: "input yaml mono",
      attrs: { spellcheck: "false" },
      aria: { label: "Strategy YAML" },
    });
    this.editor.addEventListener("input", () => this.preview());
    this.sch = h("div", { class: "strat-sch" });
    this.msg = h("div", { class: "form-msg", role: "status" });
    this.title = h("h2", { class: "panel-title", text: "Strategies" });

    this.el = h(
      "div",
      { class: "view-strategies split" },
      h(
        "section",
        {
          class: "panel strat-side",
          data: { panel: "strategies-list" },
          aria: { label: "Strategy list" },
        },
        h(
          "div",
          { class: "panel-head" },
          h("span", { class: "panel-title", text: "Saved" }),
          button("New strategy", () => this.create(), "ghost"),
        ),
        this.list,
      ),
      h(
        "section",
        {
          class: "panel strat-main",
          data: { panel: "strategies-editor" },
          aria: { label: "Strategy editor" },
        },
        h(
          "div",
          { class: "panel-head" },
          this.title,
          h(
            "div",
            { class: "panel-actions" },
            button("Revert", () => void this.select(this.selected), "ghost"),
            button("Save", () => void this.save(), "secondary"),
            button("Run backtest", () => void this.run(), "primary"),
          ),
        ),
        h("div", { class: "strat-body" }, this.editor, this.sch),
        this.msg,
      ),
    );
    ctx.whenUp(() => void this.load());
    ctx.bus.on("strategies-changed", (name) => void this.load(name));
  }

  async load(select: string | null = this.selected): Promise<void> {
    try {
      this.items = await this.ctx.api.strategies();
    } catch (err) {
      this.msg.textContent = `Could not load strategies: ${(err as Error).message}`;
      return;
    }
    replace(
      this.list,
      ...this.items.map((d) => {
        const b = h(
          "button",
          {
            class: "strat-item",
            role: "option",
            attrs: { type: "button" },
            aria: { selected: "false", label: d.name },
          },
          h("span", { class: "strat-name", text: d.name }),
          h("span", { class: "strat-desc muted", text: d.description }),
        );
        b.dataset.name = d.name;
        b.addEventListener("click", () => void this.select(d.name));
        return b;
      }),
    );
    const keep = select && this.items.some((d) => d.name === select);
    await this.select(keep ? select : (this.items[0]?.name ?? null));
  }

  private async select(name: string | null): Promise<void> {
    this.selected = name;
    for (const b of this.list.querySelectorAll<HTMLElement>(".strat-item")) {
      b.setAttribute("aria-selected", String(b.dataset.name === name));
    }
    this.title.textContent = name ?? "Strategies";
    this.msg.textContent = "";
    if (!name) {
      this.editor.value = "";
      replace(this.sch);
      return;
    }
    try {
      this.editor.value = (await this.ctx.api.strategy(name)).yaml;
      this.preview();
    } catch (err) {
      this.msg.textContent = `Could not load ${name}: ${(err as Error).message}`;
    }
  }

  private create(): void {
    this.ctx.bus.emit("confirm-strategy", {
      type: "confirm_strategy",
      spec: TEMPLATE,
      yaml: toYaml(TEMPLATE),
    });
  }

  private preview(): void {
    try {
      replace(this.sch, schematic(parseSpec(this.editor.value)));
      this.msg.textContent = "";
    } catch (err) {
      if (this.editor.value) this.msg.textContent = (err as Error).message;
    }
  }

  private async save(): Promise<void> {
    try {
      parseSpec(this.editor.value);
      const res = await this.ctx.api.saveStrategy(this.editor.value, true);
      this.msg.textContent = `Saved ${res.path ?? `strategies/${res.spec.name}.yml`}`;
      this.ctx.journal("strategy", `Saved strategy ${res.spec.name}`);
      this.ctx.bus.emit("strategies-changed", res.spec.name);
    } catch (err) {
      this.msg.textContent = `Not saved: ${(err as Error).message}`;
    }
  }

  private async run(): Promise<void> {
    const name = this.selected;
    if (!name) return;
    try {
      const started = await this.ctx.api.startBacktest({ strategy: name, mode: "prior_data" });
      this.ctx.activeStrategy.set(name);
      this.ctx.bus.emit("backtest", {
        type: "backtest",
        mode: started.mode,
        run_id: started.run_id,
        strategy: name,
      });
    } catch (err) {
      this.msg.textContent = `Backtest did not start: ${(err as Error).message}`;
    }
  }
}
