/**
 * Strategy confirm window: schematic in words, the YAML, and Confirm / Edit / Discard.
 * Nothing is saved until the human presses Confirm (POST /strategies).
 */

import type { Ctx } from "../app/context";
import type { ConfirmStrategyAction, StrategySpec } from "../api/types";
import { Modal } from "../components/Modal";
import { button, h, replace } from "../lib/dom";
import { schematic } from "./schematic";
import { SpecError, parseSpec, toYaml } from "./specio";

export class ConfirmStrategyModal extends Modal {
  private readonly sch: HTMLElement;
  private readonly yaml: HTMLTextAreaElement;
  private readonly err: HTMLElement;
  private readonly editBtn: HTMLButtonElement;
  private spec: StrategySpec | null = null;
  /** YAML of the last spec saved here, so a repeat proposal does not reopen the window. */
  private lastSaved: string | null = null;

  constructor(private readonly ctx: Ctx) {
    super("Confirm strategy", "dialog-lg");
    this.sch = h("div", { class: "confirm-sch" });
    this.yaml = h("textarea", {
      class: "input yaml mono",
      attrs: { readonly: true, spellcheck: "false", rows: 16 },
      aria: { label: "Strategy YAML" },
    });
    this.yaml.addEventListener("input", () => this.reparse());
    this.err = h("div", { class: "form-error", role: "alert" });
    this.body.append(
      h(
        "div",
        { class: "confirm-grid" },
        this.sch,
        h("div", { class: "confirm-yaml" }, this.yaml, this.err),
      ),
    );
    this.editBtn = button("Edit", () => this.edit(), "secondary");
    this.actions.append(
      button("Discard", () => this.discard(), "ghost"),
      this.editBtn,
      button("Confirm", () => void this.confirm(), "primary"),
    );
    ctx.bus.on("confirm-strategy", (a) => this.show(a));
  }

  show(a: ConfirmStrategyAction): void {
    const yaml = a.yaml ?? toYaml(a.spec);
    if (yaml === this.lastSaved) {
      this.ctx.toast(`${a.spec.name} is already saved`);
      return;
    }
    this.spec = a.spec;
    this.title = `Confirm strategy: ${a.spec.name}`;
    this.yaml.value = a.yaml ?? toYaml(a.spec);
    this.yaml.readOnly = true;
    this.editBtn.textContent = "Edit";
    this.err.textContent = "";
    replace(this.sch, schematic(a.spec));
    this.open();
    this.yaml.scrollTop = 0;
    this.ctx.pendingStrategy.set({
      name: a.spec.name,
      confirm: () => this.confirm(),
      cancel: () => this.discard(),
    });
  }

  protected override onClose(): void {
    this.ctx.pendingStrategy.set(null);
  }

  private edit(): void {
    this.yaml.readOnly = !this.yaml.readOnly;
    this.editBtn.textContent = this.yaml.readOnly ? "Edit" : "Done editing";
    if (!this.yaml.readOnly) this.yaml.focus();
  }

  private reparse(): void {
    try {
      this.spec = parseSpec(this.yaml.value);
      this.err.textContent = "";
      replace(this.sch, schematic(this.spec));
    } catch (err) {
      this.err.textContent = (err as Error).message;
    }
  }

  private discard(): void {
    this.ctx.journal("strategy", `Discarded proposed strategy ${this.spec?.name ?? ""}`.trim());
    this.close();
  }

  private async confirm(): Promise<boolean> {
    try {
      parseSpec(this.yaml.value);
    } catch (err) {
      this.err.textContent = err instanceof SpecError ? err.message : String(err);
      return false;
    }
    try {
      const res = await this.ctx.api.saveStrategy(this.yaml.value);
      const name = res.spec.name;
      this.ctx.toast(`Saved ${res.path ?? `strategies/${name}.yml`}`);
      this.ctx.journal("strategy", `Saved strategy ${name}`);
      this.lastSaved = this.yaml.value;
      this.ctx.bus.emit("strategies-changed", name);
      this.close();
      return true;
    } catch (err) {
      this.err.textContent = `Save failed: ${(err as Error).message}`;
      return false;
    }
  }
}
