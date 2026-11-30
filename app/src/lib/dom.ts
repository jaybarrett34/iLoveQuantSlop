/** Tiny typed DOM builder. Every view in the app is built from these helpers. */

type Child = Node | string | number | null | undefined | false;
type Listener = (ev: Event) => void;

export interface Props {
  class?: string;
  text?: string;
  title?: string;
  role?: string;
  hidden?: boolean;
  aria?: Record<string, string | number | boolean>;
  data?: Record<string, string | number>;
  attrs?: Record<string, string | number | boolean>;
  style?: Partial<Record<string, string>>;
  on?: Partial<Record<keyof HTMLElementEventMap, Listener>>;
}

export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: Props = {},
  ...children: Child[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  if (props.class) el.className = props.class;
  if (props.text !== undefined) el.textContent = props.text;
  if (props.title) el.title = props.title;
  if (props.role) el.setAttribute("role", props.role);
  if (props.hidden) el.hidden = true;
  for (const [k, v] of Object.entries(props.aria ?? {})) el.setAttribute(`aria-${k}`, String(v));
  for (const [k, v] of Object.entries(props.data ?? {})) el.dataset[k] = String(v);
  for (const [k, v] of Object.entries(props.attrs ?? {})) {
    if (v === false) continue;
    el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const [k, v] of Object.entries(props.style ?? {})) {
    if (v !== undefined) el.style.setProperty(k, v);
  }
  for (const [ev, fn] of Object.entries(props.on ?? {})) {
    if (fn) el.addEventListener(ev, fn);
  }
  append(el, ...children);
  return el;
}

export function append(parent: Node, ...children: Child[]): void {
  for (const c of children) {
    if (c === null || c === undefined || c === false) continue;
    parent.appendChild(typeof c === "object" ? c : document.createTextNode(String(c)));
  }
}

export function clear(el: Element): void {
  while (el.firstChild) el.removeChild(el.firstChild);
}

export function replace(el: Element, ...children: Child[]): void {
  clear(el);
  append(el, ...children);
}

/** A button with the Industry classes. `variant` maps to .btn-<variant>. */
export function button(
  label: string,
  onClick: (ev: MouseEvent) => void,
  variant: "primary" | "secondary" | "ghost" | "danger" = "secondary",
  props: Props = {},
): HTMLButtonElement {
  const b = h("button", {
    ...props,
    class: `btn btn-${variant} ${props.class ?? ""}`.trim(),
    text: label,
    attrs: { type: "button", ...(props.attrs ?? {}) },
  });
  b.addEventListener("click", (ev) => onClick(ev as MouseEvent));
  return b;
}

/** An accessible on/off switch (role=switch). */
export class Switch {
  readonly el: HTMLButtonElement;
  private on = false;

  constructor(
    label: string,
    private readonly onChange: (on: boolean) => void,
    readonly visibleLabel = true,
  ) {
    this.el = h(
      "button",
      {
        class: "switch",
        role: "switch",
        aria: { checked: "false", label },
        attrs: { type: "button" },
      },
      h("span", { class: "switch-track" }, h("span", { class: "switch-thumb" })),
      visibleLabel ? h("span", { class: "switch-label", text: label }) : null,
    );
    this.el.addEventListener("click", () => {
      this.set(!this.on);
      this.onChange(this.on);
    });
  }

  get value(): boolean {
    return this.on;
  }

  set(on: boolean): void {
    this.on = on;
    this.el.setAttribute("aria-checked", String(on));
  }
}

/** A segmented single-choice control with radio semantics. */
export class Segmented<T extends string> {
  readonly el: HTMLDivElement;
  private readonly buttons = new Map<T, HTMLButtonElement>();
  private current: T;

  constructor(
    label: string,
    options: readonly { value: T; label: string }[],
    initial: T,
    private readonly onChange: (v: T) => void,
    extraClass = "",
  ) {
    this.current = initial;
    this.el = h("div", { class: `seg ${extraClass}`.trim(), role: "radiogroup", aria: { label } });
    for (const opt of options) {
      const b = h("button", {
        class: "seg-opt",
        role: "radio",
        text: opt.label,
        attrs: { type: "button" },
        aria: { checked: String(opt.value === initial) },
      });
      b.addEventListener("click", () => {
        if (this.current === opt.value) return;
        this.set(opt.value);
        this.onChange(opt.value);
      });
      this.buttons.set(opt.value, b);
      this.el.appendChild(b);
    }
  }

  get value(): T {
    return this.current;
  }

  set(v: T): void {
    this.current = v;
    for (const [k, b] of this.buttons) b.setAttribute("aria-checked", String(k === v));
  }
}

/** A square icon button drawn from one SVG path (16 by 16 viewBox). */
export function iconButton(label: string, path: string, onClick: () => void): HTMLButtonElement {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "16");
  svg.setAttribute("height", "16");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(ns, "path");
  p.setAttribute("fill", "currentColor");
  p.setAttribute("d", path);
  svg.appendChild(p);
  const b = h("button", {
    class: "btn btn-ghost btn-icon",
    attrs: { type: "button" },
    aria: { label },
    title: label,
  });
  b.appendChild(svg);
  b.addEventListener("click", onClick);
  return b;
}
