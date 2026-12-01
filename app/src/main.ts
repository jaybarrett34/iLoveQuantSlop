/**
 * Renderer entry: builds the shell (header, five tabs that all stay mounted, the
 * live-orders bar) and starts the backend link.
 */

import "@fontsource/barlow/400.css";
import "@fontsource/barlow/500.css";
import "@fontsource/barlow/700.css";
import "@fontsource/barlow-condensed/400.css";
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/jetbrains-mono/400.css";
import "./styles/industry.css";
import "./styles/app.css";

import { ApiClient } from "./api/client";
import { BackendLink, Ctx } from "./app/context";
import type { TabId } from "./app/context";
import { bridge } from "./bridge";
import { BackendBanner, Toasts } from "./components/Banner";
import { AboutDialog } from "./components/dialogs";
import { Header, TABS } from "./components/Header";
import { LiveOrdersBar } from "./components/LiveOrdersBar";
import { ChatPanel } from "./chat/ChatPanel";
import { DeskView } from "./desk/DeskView";
import { h } from "./lib/dom";
import { ConfirmStrategyModal } from "./strategy/ConfirmStrategyModal";
import { JournalView } from "./views/JournalView";
import { LabelsView } from "./views/LabelsView";
import { ResultsView } from "./views/ResultsView";
import { StrategiesView } from "./views/StrategiesView";

/** A tab's content with its own assistant, scoped to that tab, on the right. */
function withChat(ctx: Ctx, content: HTMLElement, scope: "strategies" | "results" | "journal") {
  return h("div", { class: "with-chat" }, content, new ChatPanel(ctx, { scope }).el);
}

class App {
  private readonly views = new Map<TabId, HTMLElement>();
  private readonly header: Header;

  constructor(private readonly ctx: Ctx) {
    const about = new AboutDialog(ctx);
    this.header = new Header(
      ctx,
      (id) => this.select(id),
      () => void about.show(),
    );
    new ConfirmStrategyModal(ctx);
    const content: Record<TabId, HTMLElement> = {
      desk: new DeskView(ctx).el,
      strategies: withChat(ctx, new StrategiesView(ctx).el, "strategies"),
      results: withChat(ctx, new ResultsView(ctx).el, "results"),
      labels: new LabelsView(ctx).el,
      journal: withChat(ctx, new JournalView(ctx).el, "journal"),
    };
    const main = h("main", { class: "views" });
    for (const t of TABS) {
      const view = h(
        "div",
        {
          class: "view",
          role: "tabpanel",
          attrs: { id: `view-${t.id}` },
          aria: { labelledby: `tab-${t.id}` },
        },
        content[t.id],
      );
      this.views.set(t.id, view);
      main.appendChild(view);
    }
    const root = document.getElementById("app") ?? document.body;
    root.append(
      h(
        "div",
        { class: "shell" },
        this.header.el,
        new BackendBanner(ctx).el,
        main,
        new LiveOrdersBar(ctx).el,
      ),
      new Toasts(ctx).el,
    );
    ctx.bus.on("tab", (id) => this.select(id));
    bridge.onMenu((item) => {
      if (item === "about") void about.show();
    });
    this.select("desk");
  }

  /** Hide, never destroy: every tab keeps its state (chart, chat, forms). */
  select(id: TabId): void {
    for (const [k, v] of this.views) v.hidden = k !== id;
    this.header.select(id);
  }
}

async function boot(): Promise<void> {
  const config = await bridge.config();
  const ctx = new Ctx(new ApiClient(config.backendUrl), bridge);
  new App(ctx);
  new BackendLink(ctx).start();
}

void boot();
