/**
 * Mock market and simulator for the mock backend: seeded 1m bars, a tiny paper broker
 * and a bracket backtest that emits the same BacktestEvent stream as the real API.
 * Every number here is synthetic and only exists so the UI can be exercised.
 */

export const TICK = 0.25;
export const TICK_VALUE = 0.5;
const COST_TICKS = 2.77;

/** Mulberry32: small seeded PRNG. */
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const roundTick = (p) => Math.round(p / TICK) * TICK;

/** One RTH session of 1m bars (08:30 CT = 14:30 UTC) as a seeded random walk. */
export function sessionBars(seed, start = Date.UTC(2025, 2, 14, 14, 30), n = 390, open = 20000) {
  const r = rng(seed);
  const bars = [];
  let price = open;
  for (let i = 0; i < n; i++) {
    const o = price;
    const drift = (r() - 0.5) * 12;
    const c = roundTick(o + drift);
    const h = roundTick(Math.max(o, c) + r() * 4);
    const l = roundTick(Math.min(o, c) - r() * 4);
    bars.push({
      ts: new Date(start + i * 60_000).toISOString(),
      o,
      h,
      l,
      c,
      v: Math.round(200 + r() * 800),
    });
    price = c;
  }
  return bars;
}

export function atr(bars, n = 14) {
  const tail = bars.slice(-n - 1);
  let sum = 0;
  for (let i = 1; i < tail.length; i++) {
    const b = tail[i];
    const pc = tail[i - 1].c;
    sum += Math.max(b.h - b.l, Math.abs(b.h - pc), Math.abs(b.l - pc));
  }
  return tail.length > 1 ? sum / (tail.length - 1) : 4;
}

function stamp(bar, r) {
  return new Date(Date.parse(bar.ts) + Math.floor(r() * 60) * 1000).toISOString();
}

function trade(order, entry, exit) {
  const pts = (exit.price - entry.price) * (order.side === "buy" ? 1 : -1);
  const ticks = pts / TICK - COST_TICKS;
  return {
    client_id: order.client_id,
    side: order.side,
    qty: order.qty,
    entry_ts: entry.ts,
    entry_price: entry.price,
    exit_ts: exit.ts,
    exit_price: exit.price,
    exit_reason: exit.reason,
    pnl_ticks: ticks,
    pnl_usd: ticks * TICK_VALUE * order.qty,
    source: "strategy",
  };
}

/** Bracket strategy over bars: a limit at the close every `every` bars when flat. */
export function simulate(bars, seed, every = 45) {
  const r = rng(seed * 7 + 1);
  const steps = [];
  const trades = [];
  let order = null;
  let entry = null;
  let n = 0;
  const exitSide = (o) => (o.side === "buy" ? "sell" : "buy");
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    steps.push(["bar", b]);
    if (order && !entry && i > order.bar) {
      const through = order.side === "buy" ? b.l < order.price : b.h > order.price;
      if (through) {
        entry = {
          client_id: order.client_id,
          ts: stamp(b, r),
          side: order.side,
          qty: order.qty,
          price: order.price,
          reason: "entry",
        };
        steps.push(["fill", entry]);
      }
    }
    if (order && entry) {
      const s = order.side === "buy" ? 1 : -1;
      const hitStop = s > 0 ? b.l <= order.stop_loss : b.h >= order.stop_loss;
      const hitTp = s > 0 ? b.h >= order.take_profit : b.l <= order.take_profit;
      const last = i === bars.length - 1;
      if (hitStop || hitTp || last) {
        const reason = hitStop ? "stop_loss" : hitTp ? "take_profit" : "session_end";
        const price = hitStop ? order.stop_loss : hitTp ? order.take_profit : b.c;
        const exit = {
          client_id: order.client_id,
          ts: stamp(b, r),
          side: exitSide(order),
          qty: order.qty,
          price,
          reason,
        };
        steps.push(["fill", exit]);
        const t = trade(order, entry, exit);
        trades.push(t);
        steps.push(["trade_closed", t]);
        order = null;
        entry = null;
      }
    }
    if (!order && i >= 20 && i % every === 0 && i < bars.length - 30) {
      const side = r() < 0.5 ? "buy" : "sell";
      const risk = roundTick(Math.max(1.5 * atr(bars.slice(0, i + 1)), 4));
      const s = side === "buy" ? 1 : -1;
      const price = roundTick(b.c - s * TICK);
      n += 1;
      order = {
        client_id: `bt-${seed}-${n}`,
        side,
        qty: 1,
        type: "limit",
        price,
        stop_loss: roundTick(price - s * risk),
        take_profit: roundTick(price + s * 2 * risk),
        source: "strategy",
        note: "",
        bar: i,
      };
      const { bar: _bar, ...wire } = order;
      steps.push(["order_placed", wire]);
    }
  }
  return { steps, trades };
}

export function stats(trades) {
  const wins = trades.filter((t) => t.pnl_usd > 0).length;
  const net = trades.reduce((a, t) => a + t.pnl_usd, 0);
  const gw = trades.filter((t) => t.pnl_usd > 0).reduce((a, t) => a + t.pnl_usd, 0);
  const gl = -trades.filter((t) => t.pnl_usd < 0).reduce((a, t) => a + t.pnl_usd, 0);
  let peak = 0;
  let eq = 0;
  let dd = 0;
  for (const t of trades) {
    eq += t.pnl_usd;
    peak = Math.max(peak, eq);
    dd = Math.max(dd, peak - eq);
  }
  return {
    trades: trades.length,
    wins,
    win_rate: trades.length ? wins / trades.length : 0,
    net_usd: net,
    avg_usd: trades.length ? net / trades.length : 0,
    profit_factor: gl > 0 ? gw / gl : null,
    max_drawdown_usd: dd,
    null_p_value: null,
  };
}

function pctl(sorted, q) {
  const i = Math.min(sorted.length - 1, Math.max(0, Math.round(q * (sorted.length - 1))));
  return sorted[i];
}

/** Every event of one run, ending in summary. */
export function backtestEvents(runId, req) {
  const mc = req.mode === "monte_carlo";
  const seed = req.seed ?? 7;
  const bars = sessionBars(mc ? seed * 1000 + 1 : 314);
  const shown = simulate(bars, seed);
  const ev = [];
  const push = (kind, payload) => ev.push({ run_id: runId, seq: ev.length, kind, payload });
  push("start", {
    mode: req.mode,
    strategy: req.strategy,
    bars_total: bars.length,
    warmup_bars: 0,
    seed,
    date: req.date ?? null,
    simulated_fills: true,
  });
  for (const [kind, payload] of shown.steps) push(kind, payload);
  if (!mc) {
    push("summary", stats(shown.trades));
    return ev;
  }
  const runs = Math.max(1, Math.min(req.runs ?? 100, 300));
  const nets = [];
  const all = [];
  for (let k = 0; k < runs; k++) {
    const t = k === 0 ? shown.trades : simulate(sessionBars(seed * 1000 + 1 + k), seed + k).trades;
    nets.push(t.reduce((a, x) => a + x.pnl_usd, 0));
    all.push(...t);
  }
  nets.sort((a, b) => a - b);
  const pooled = stats(all);
  push("summary", {
    runs,
    seed,
    generator: "random_walk",
    trades: all.length,
    win_rate: pooled.win_rate,
    avg_usd: pooled.avg_usd,
    p5_run_usd: pctl(nets, 0.05),
    p50_run_usd: pctl(nets, 0.5),
    p95_run_usd: pctl(nets, 0.95),
    shown_run: {
      strategy: req.strategy,
      mode: "monte_carlo",
      seed,
      bars: bars.length,
      trades: shown.trades,
      equity: [],
      stats: stats(shown.trades),
    },
  });
  return ev;
}
