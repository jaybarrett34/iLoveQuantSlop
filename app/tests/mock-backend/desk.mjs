/** Mock desk: live bars, a paper broker that holds working orders, drafts and auto-approve. */

import { atr, rng, roundTick, sessionBars } from "./market.mjs";
import { HttpError } from "./stores.mjs";

export class MockDesk {
  constructor() {
    const end = Math.floor(Date.now() / 60_000) * 60_000;
    this.bars = sessionBars(11, end - 390 * 60_000, 390);
    this.r = rng(99);
    this.drafts = new Map();
    this.working = [];
    this.sent = new Set();
    this.position = { qty: 0, avg: null };
    this.autoApprove = false;
    this.approvedToday = 0;
    this.seq = 0;
    this.listeners = new Set();
  }

  get last() {
    return this.bars.at(-1);
  }

  /** Advance one simulated minute and tell subscribers. */
  tick() {
    const prev = this.last;
    const o = prev.c;
    const c = roundTick(o + (this.r() - 0.5) * 10);
    const bar = {
      ts: new Date(Date.parse(prev.ts) + 60_000).toISOString(),
      o,
      c,
      h: roundTick(Math.max(o, c) + this.r() * 3),
      l: roundTick(Math.min(o, c) - this.r() * 3),
      v: 300,
    };
    this.bars.push(bar);
    if (this.bars.length > 2000) this.bars.shift();
    for (const fn of this.listeners) fn(bar);
  }

  checks(ticket) {
    const last = this.last.c;
    const a = atr(this.bars);
    return [
      { name: "account_kind", passed: true, reason: "practice account" },
      { name: "execution_switch", passed: true, reason: "paper broker" },
      {
        name: "max_position",
        passed: Math.abs(this.position.qty) + ticket.qty <= 3,
        reason: "at most 3 contracts",
      },
      {
        name: "limit_near_last",
        passed: Math.abs(ticket.price - last) <= 3 * a,
        reason: "limit within 3 ATR of last (mock is lenient)",
      },
      { name: "bracket_sane", passed: true, reason: "stop and target on the right sides" },
    ];
  }

  draft(req) {
    const s = req.side === "buy" ? 1 : -1;
    if (!(s * (req.price - req.stop_loss) > 0 && s * (req.take_profit - req.price) > 0)) {
      throw new HttpError(422, "E_GUARDRAIL_BLOCK", "invalid bracket");
    }
    this.seq += 1;
    const ticket = {
      client_id: req.client_id ?? `t-mock-${this.seq}`,
      side: req.side,
      qty: req.qty ?? 1,
      type: "limit",
      price: req.price,
      stop_loss: req.stop_loss,
      take_profit: req.take_profit,
      source: req.source ?? "ai_approved",
      note: req.note ?? "",
    };
    this.drafts.set(ticket.client_id, ticket);
    const checks = this.checks(ticket);
    const verdict = { passed: checks.every((c) => c.passed), checks };
    const conf = req.calibrated_confidence ?? null;
    const approve = this.autoApprove && verdict.passed && conf !== null && conf >= 0.6;
    const auto = { approve, reasons: approve ? [] : ["auto-approve off or below threshold"] };
    const submitted = approve ? this.submit(ticket, "ai_auto") : null;
    if (approve) this.approvedToday += 1;
    const tickUsd = 2; // MNQ: 0.25 points x $0.50 per tick
    const risk = Math.abs(ticket.price - ticket.stop_loss) * tickUsd * ticket.qty;
    const reward = Math.abs(ticket.take_profit - ticket.price) * tickUsd * ticket.qty;
    return {
      type: "ticket",
      ticket,
      verdict,
      auto,
      risk_usd: risk,
      reward_usd: reward,
      calibrated_confidence: conf,
      submitted,
    };
  }

  suggest(side) {
    const last = this.last.c;
    const s = side === "buy" ? 1 : -1;
    const risk = Math.max(roundTick(1.5 * atr(this.bars)), 1);
    return this.draft({
      side,
      price: roundTick(last),
      stop_loss: roundTick(last - s * risk),
      take_profit: roundTick(last + s * 2 * risk),
      note: "drafted by the assistant",
    });
  }

  submit(ticket, source) {
    const duplicate = this.sent.has(ticket.client_id);
    if (!duplicate) {
      this.sent.add(ticket.client_id);
      this.working.push({ ...ticket, source });
    }
    return {
      client_id: ticket.client_id,
      broker_order_id: `paper-${ticket.client_id}`,
      duplicate,
      source,
    };
  }

  /** ApproveResult: refused tickets come back with accepted false, never sent. */
  approve(clientId) {
    const t = this.drafts.get(clientId);
    if (!t) throw new HttpError(404, "E_DATA_MISSING", "no such ticket");
    const checks = this.checks(t);
    const verdict = { passed: checks.every((c) => c.passed), checks };
    if (!verdict.passed) {
      return {
        accepted: false,
        message: "guardrail blocked the ticket",
        verdict,
        submitted: null,
        error_code: "E_GUARDRAIL_BLOCK",
        state: this.state(),
      };
    }
    const submitted = this.submit(t, t.source === "human" ? "human" : "ai_approved");
    return {
      accepted: true,
      message: `Working at broker, order ${submitted.broker_order_id}`,
      verdict,
      submitted,
      error_code: null,
      state: this.state(),
    };
  }

  cancelAll() {
    const n = this.working.length;
    this.working = [];
    return n;
  }

  flatten() {
    this.cancelAll();
    const fills = [];
    if (this.position.qty !== 0) {
      fills.push({
        client_id: "flatten",
        ts: new Date().toISOString(),
        side: this.position.qty > 0 ? "sell" : "buy",
        qty: Math.abs(this.position.qty),
        price: this.last.c,
        reason: "flatten",
      });
      this.position = { qty: 0, avg: null };
    }
    return fills;
  }

  state() {
    return {
      last_price: this.last.c,
      position_qty: this.position.qty,
      position_avg: this.position.avg,
      working: this.working,
      day_pnl_usd: 0,
      auto_approve: this.autoApprove,
      auto_approved_today: this.approvedToday,
      account: {
        account_id: "PRAC-MOCK",
        name: "Practice (mock)",
        kind: "practice",
        balance: 50000,
        can_trade: true,
      },
    };
  }
}
