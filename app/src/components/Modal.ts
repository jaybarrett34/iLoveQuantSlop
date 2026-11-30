/** Base modal over the native <dialog> element (focus trap and Escape come for free). */

import { h } from "../lib/dom";

let seq = 0;

export class Modal {
  readonly el: HTMLDialogElement;
  readonly body: HTMLDivElement;
  readonly actions: HTMLDivElement;
  private readonly titleEl: HTMLHeadingElement;

  constructor(title: string, extraClass = "") {
    const id = `dlg-title-${++seq}`;
    this.titleEl = h("h2", { class: "dialog-title", text: title, attrs: { id } });
    this.body = h("div", { class: "dialog-body" });
    this.actions = h("div", { class: "dialog-actions" });
    this.el = h(
      "dialog",
      { class: `dialog ${extraClass}`.trim(), aria: { labelledby: id } },
      this.titleEl,
      this.body,
      this.actions,
    );
    this.el.addEventListener("close", () => this.onClose());
    document.body.appendChild(this.el);
  }

  set title(t: string) {
    this.titleEl.textContent = t;
  }

  open(): void {
    if (!this.el.open) this.el.showModal();
  }

  close(): void {
    if (this.el.open) this.el.close();
  }

  get isOpen(): boolean {
    return this.el.open;
  }

  /** Hook for subclasses. */
  protected onClose(): void {}
}
