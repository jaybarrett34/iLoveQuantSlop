/** Model pill with a dropdown (Claude, Gemini, added models, "+ Add model"). */

import type { Ctx } from "../app/context";
import type { ModelEntry, NewModel } from "../api/types";
import { Modal } from "../components/Modal";
import { Segmented, button, h, replace } from "../lib/dom";

const BUILTINS: ModelEntry[] = [
  {
    name: "claude",
    kind: "claude",
    model: "",
    base_url: null,
    available: true,
    builtin: true,
    detail: "",
  },
  {
    name: "gemini",
    kind: "gemini",
    model: "",
    base_url: null,
    available: false,
    builtin: true,
    detail: "",
  },
];

/** Internal test model; never offered in the picker. */
const HIDDEN = new Set(["fake"]);

/** Pill text: the backend's provider wins, so fake mode never claims to be Claude. */
export function pillName(provider: string | null, active: string): string {
  return provider === "fake" ? "Offline demo" : displayName(active);
}

export function displayName(name: string): string {
  if (name === "claude") return "Claude";
  if (name === "gemini") return "Gemini";
  return name;
}

function unavailableReason(m: ModelEntry): string {
  if (m.detail) return m.detail;
  if (m.name === "gemini") return "needs GEMINI_API_KEY";
  if (m.name === "claude") return "claude CLI not found";
  return "unavailable";
}

export class ModelPicker {
  readonly el: HTMLElement;
  private models: ModelEntry[] = BUILTINS;
  private readonly pill: HTMLButtonElement;
  private readonly menu: HTMLElement;
  private readonly addDialog: AddModelDialog;

  constructor(private readonly ctx: Ctx) {
    this.pill = h("button", {
      class: "model-pill",
      attrs: { type: "button" },
      aria: { haspopup: "menu", expanded: "false", label: "Model" },
    });
    this.menu = h("div", { class: "menu", role: "menu", aria: { label: "Models" }, hidden: true });
    this.pill.addEventListener("click", (e) => {
      e.stopPropagation();
      this.toggle();
    });
    document.addEventListener("click", (e) => {
      if (!this.menu.contains(e.target as Node)) this.toggle(false);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") this.toggle(false);
    });
    this.addDialog = new AddModelDialog((m) => this.add(m));
    this.el = h("div", { class: "model-picker" }, this.pill, this.menu);
    ctx.model.subscribe(() => this.render());
    ctx.provider.subscribe(() => this.render());
    ctx.whenUp(() => void this.load());
  }

  async load(): Promise<void> {
    try {
      const list = (await this.ctx.api.models()).filter((m) => !HIDDEN.has(m.name));
      this.models = list.length ? list : BUILTINS;
      this.render();
    } catch {
      /* keep the built-in list; the banner reports outages */
    }
  }

  private async add(m: NewModel): Promise<string | null> {
    try {
      const info = await this.ctx.api.addModel(m);
      await this.load();
      this.ctx.model.set(info.name);
      this.ctx.toast(`Added model ${info.name}`);
      return null;
    } catch (err) {
      return `Could not add model: ${(err as Error).message}`;
    }
  }

  private toggle(open = this.menu.hidden): void {
    this.menu.hidden = !open;
    this.pill.setAttribute("aria-expanded", String(open));
  }

  private render(): void {
    const active = this.ctx.model.get();
    const demo = this.ctx.provider.get() === "fake";
    this.pill.textContent = pillName(this.ctx.provider.get(), active);
    this.pill.title = demo
      ? "Offline demo: scripted replies from the fake provider, no model is called"
      : `Model: ${displayName(active)}`;
    const items = this.models.map((m) => {
      const b = h(
        "button",
        {
          class: "menu-item",
          role: "menuitemradio",
          attrs: { type: "button", disabled: !m.available },
          aria: { checked: String(m.name === active) },
        },
        h("span", { text: displayName(m.name) }),
        h("span", { class: "muted", text: m.available ? m.model : unavailableReason(m) }),
      );
      b.addEventListener("click", () => {
        this.toggle(false);
        this.ctx.model.set(m.name);
      });
      return b;
    });
    const addBtn = h("button", {
      class: "menu-item",
      role: "menuitem",
      text: "+ Add model",
      attrs: { type: "button" },
    });
    addBtn.addEventListener("click", () => {
      this.toggle(false);
      this.addDialog.open();
    });
    const note = demo
      ? h("div", {
          class: "menu-note muted",
          text: "Offline demo: every model answers from the fake provider.",
        })
      : null;
    replace(
      this.menu,
      ...(note ? [note] : []),
      ...items,
      h("div", { class: "menu-sep", role: "separator" }),
      addBtn,
    );
  }
}

type Kind = "ollama" | "openai_compat";
const OLLAMA_URL = "http://localhost:11434/v1";

/** Small form: OpenAI-compatible or Ollama base URL plus model id. */
class AddModelDialog extends Modal {
  private readonly name: HTMLInputElement;
  private readonly baseUrl: HTMLInputElement;
  private readonly model: HTMLInputElement;
  private readonly kind: Segmented<Kind>;
  private readonly err: HTMLElement;

  constructor(private readonly onSave: (m: NewModel) => Promise<string | null>) {
    super("Add model", "dialog-sm");
    const field = (label: string, input: HTMLInputElement) =>
      h("label", { class: "field" }, h("span", { text: label }), input);
    this.name = h("input", {
      class: "input",
      attrs: { placeholder: "local_llama", autocomplete: "off" },
    });
    this.baseUrl = h("input", { class: "input", attrs: { value: OLLAMA_URL } });
    this.model = h("input", { class: "input", attrs: { placeholder: "llama3.1:8b" } });
    this.kind = new Segmented<Kind>(
      "Provider type",
      [
        { value: "ollama", label: "Ollama" },
        { value: "openai_compat", label: "OpenAI-compatible" },
      ],
      "ollama",
      (k) => {
        if (k === "ollama") this.baseUrl.value = OLLAMA_URL;
        else if (this.baseUrl.value === OLLAMA_URL) this.baseUrl.value = "https://";
      },
    );
    this.err = h("div", { class: "form-error", role: "alert" });
    this.body.append(
      h("p", {
        class: "muted",
        text: "Any /v1/chat/completions endpoint. API keys stay in the backend .env file.",
      }),
      h("div", { class: "field" }, h("span", { text: "Type" }), this.kind.el),
      field("Name", this.name),
      field("Base URL", this.baseUrl),
      field("Model", this.model),
      this.err,
    );
    this.actions.append(
      button("Cancel", () => this.close(), "secondary"),
      button("Add model", () => void this.save(), "primary"),
    );
  }

  private async save(): Promise<void> {
    const m: NewModel = {
      name: this.name.value.trim(),
      kind: "openai_compat",
      base_url: this.baseUrl.value.trim(),
      model: this.model.value.trim(),
    };
    if (!/^[a-z0-9_]{1,64}$/.test(m.name)) {
      this.err.textContent = "Name: lowercase letters, digits or underscores.";
      return;
    }
    if (!/^https?:\/\/.+/.test(m.base_url)) {
      this.err.textContent = "Base URL must start with http:// or https://.";
      return;
    }
    if (!m.model) {
      this.err.textContent = "Model is required.";
      return;
    }
    const failure = await this.onSave(m);
    this.err.textContent = failure ?? "";
    if (!failure) this.close();
  }
}
