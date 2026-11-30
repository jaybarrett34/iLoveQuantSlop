/** Desk tab: chart on the left, assistant on the right. */

import type { Ctx } from "../app/context";
import { ChatPanel } from "../chat/ChatPanel";
import { h } from "../lib/dom";
import { BacktestPlayer } from "./BacktestPlayer";
import { ChartPanel } from "./ChartPanel";

export class DeskView {
  readonly el: HTMLElement;
  readonly chart: ChartPanel;
  readonly chat: ChatPanel;
  readonly player: BacktestPlayer;

  constructor(ctx: Ctx) {
    this.chart = new ChartPanel(ctx);
    this.chat = new ChatPanel(ctx);
    this.player = new BacktestPlayer(ctx, this.chart, this.chat);
    this.el = h("div", { class: "desk" }, this.chart.el, this.chat.el);
    ctx.bus.on("backtest", (a) => {
      ctx.bus.emit("tab", "desk");
      this.player.play(a);
    });
  }
}
