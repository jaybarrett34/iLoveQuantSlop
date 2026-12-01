/**
 * Mock ilqs backend for UI development and the Playwright suite. It serves the routes of
 * src/ilqs/api with the same wire contract (src/ilqs/api/schemas.py, mirrored in
 * src/api/types.ts), including /rubric, /reviews/queue, /notes and /settings/offline.
 *
 * Env: MOCK_PORT (8765), MOCK_DATA_DIR (temp folder), MOCK_PACE_SECONDS (10, wall time of
 * one animated backtest), MOCK_BAR_MS (1000, live bar interval), MOCK_REPO (repo root,
 * read only: seed strategies, rubric, note titles).
 */

import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { WebSocketServer } from "ws";
import { REVIEW_QUEUE, SAMPLE_RESULTS, loadNotes, loadRubric } from "./content.mjs";
import { MockDesk } from "./desk.mjs";
import { backtestEvents } from "./market.mjs";
import { HttpError, LabelsStore, ModelRegistry, ResultsStore, StrategyStore } from "./stores.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const REPO = process.env.MOCK_REPO ?? path.resolve(here, "..", "..", "..");
const PORT = Number(process.env.MOCK_PORT ?? 8765);
const DATA = process.env.MOCK_DATA_DIR ?? fs.mkdtempSync(path.join(os.tmpdir(), "ilqs-mock-"));
const PACE = Number(process.env.MOCK_PACE_SECONDS ?? 10);
const BAR_MS = Number(process.env.MOCK_BAR_MS ?? 1000);

const strategies = new StrategyStore(path.join(DATA, "strategies"));
const labels = new LabelsStore(path.join(DATA, "labels"));
const results = new ResultsStore(path.join(DATA, "results"));
const models = new ModelRegistry(path.join(DATA, "cache", "models.json"));
const desk = new MockDesk();
const rubric = loadRubric(REPO);
const notes = loadNotes(REPO);
const jobs = new Map();
let offline = false;
let runSeq = 0;

function seed() {
  const src = path.join(REPO, "strategies");
  if (fs.existsSync(src)) {
    for (const f of fs.readdirSync(src).filter((x) => x.endsWith(".yml"))) {
      const dest = path.join(strategies.dir, f);
      if (!fs.existsSync(dest)) fs.copyFileSync(path.join(src, f), dest);
    }
  }
  if (!strategies.list().length) {
    strategies.save({
      name: "trend_pullback",
      description: "Trend pullback.",
      entry: { when: "close > ema20" },
    });
  }
  if (!results.names().length) results.write("smoke", SAMPLE_RESULTS);
}

/** labels/reviews_to_score.jsonl when present (same file the real store reads), else built-ins. */
function reviewQueue() {
  const p = path.join(labels.dir, "reviews_to_score.jsonl");
  if (!fs.existsSync(p)) return REVIEW_QUEUE;
  return fs
    .readFileSync(p, "utf8")
    .split("\n")
    .filter((l) => l.trim())
    .map((l) => JSON.parse(l));
}

const MC_WORDS = ["monte carlo", "simulate", "random"];
const REPLAY_WORDS = ["replay", "backtest", "history", "historical"];
const DATE_RE = /\b(20\d\d-\d\d-\d\d)\b/;

function createJob(req) {
  runSeq += 1;
  const runId = `mock-${Date.now().toString(36)}-${runSeq}`;
  jobs.set(runId, {
    strategy: req.strategy,
    mode: req.mode ?? "prior_data",
    date: req.date ?? null,
    seed: req.seed ?? 7,
    runs: req.runs ?? 100,
    speed: req.speed ?? 1,
  });
  return runId;
}

/** Rule-based assistant, same routing as src/ilqs/api/fallbacks/assistant.py plus "propose". */
function chatTurn(body) {
  const text = String(body.text ?? "");
  if (!text) throw new HttpError(422, "E_DATA_INVALID", "text is required");
  const low = text.toLowerCase();
  const names = strategies.list().map((s) => s.name);
  const name =
    names.find((n) => low.includes(n) || low.includes(n.replaceAll("_", " "))) ?? names[0];
  const calls = [];
  const actions = [];
  let reply;
  const mode = MC_WORDS.some((w) => low.includes(w))
    ? "monte_carlo"
    : REPLAY_WORDS.some((w) => low.includes(w)) || DATE_RE.test(low)
      ? "prior_data"
      : null;
  if (mode) {
    const date = DATE_RE.exec(text)?.[1];
    const args = { strategy: name, ...(date ? { date } : {}) };
    const tool = mode === "monte_carlo" ? "run_monte_carlo" : "replay_strategy";
    const runId = createJob({ ...args, mode });
    calls.push(call(tool, args, { run_id: runId, mode, strategy: name }));
    actions.push({ type: "backtest", mode, ...args, run_id: runId, tool });
    reply = `Running ${mode === "monte_carlo" ? "Monte Carlo" : "a replay"} of ${name}.`;
  } else if (/\b(buy|long|sell|short)\b/.test(low)) {
    const side = /\b(buy|long)\b/.test(low) ? "buy" : "sell";
    const view = desk.suggest(side);
    calls.push(call("draft_order", { side }, { ticket: view.ticket, sent: false }));
    actions.push(view);
    reply = `Drafted a ${side} limit with a bracket. Review it before approving.`;
  } else if (/\b(propose|new strategy|idea)\b/.test(low)) {
    const spec = {
      name: "assistant_orb",
      version: 1,
      description: "Opening range breakout long, one trade a day.",
      bar_minutes: 5,
      filters: ["minute_of_day >= 525"],
      entry: { when: "close > or_high", side: "buy", order: "limit", price: "or_high" },
      exit: { stop_atr_mult: 1.0, target_r: 2, flat_by_ct: "14:45" },
      qty: 1,
      max_trades_per_day: 1,
      conditions: { regime: "trend", volatility: "any", session: "rth", notes: "" },
      source: "assistant",
    };
    calls.push(call("propose_strategy", { spec }, { spec, saved: false }));
    actions.push({ type: "confirm_strategy", spec, yaml: strategies.toYaml(spec) });
    reply = "Here is a strategy for you to confirm. Nothing is saved until you press Confirm.";
  } else {
    reply = `(fake model) I read your message: ${text.slice(0, 200)}`;
  }
  return {
    messages: [{ role: "assistant", content: reply }],
    tool_calls: calls,
    ui_actions: actions,
    flags: [],
  };
}

/** A ToolCallRecord for a successful call. */
function call(name, args, output) {
  return {
    id: `call_${name}`,
    name,
    args,
    ok: true,
    output,
    error_code: null,
    error: null,
    external: false,
    rerouted_from: null,
  };
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", (c) => (data += c));
    req.on("end", () => {
      if (!data) return resolve({});
      try {
        resolve(JSON.parse(data));
      } catch {
        reject(new HttpError(422, "E_DATA_INVALID", "body is not JSON"));
      }
    });
  });
}

/** [method, regex, handler(match, body, url)] */
const routes = [
  [
    "GET",
    /^\/health$/,
    () => ({
      status: "ok",
      version: "0.1.0-mock",
      provider: "fake",
      broker: "MockDesk",
      offline,
      execution_enabled: false,
      live_broker: false,
      components: { backend: "mock" },
    }),
  ],
  [
    "GET",
    /^\/bars$/,
    (_m, _b, url) => ({
      source: "mock",
      timeframe: "1m",
      bars: desk.bars.slice(-Number(url.searchParams.get("limit") ?? 390)),
    }),
  ],
  ["GET", /^\/state$/, () => desk.state()],
  ["POST", /^\/orders\/draft$/, (_m, b) => desk.draft(b)],
  ["POST", /^\/orders\/approve$/, (_m, b) => desk.approve(String(b.client_id ?? ""))],
  [
    "POST",
    /^\/orders\/cancel_all$/,
    () => {
      const cancelled = desk.cancelAll();
      return { ...desk.state(), cancelled };
    },
  ],
  [
    "POST",
    /^\/orders\/flatten$/,
    () => {
      const fills = desk.flatten();
      return { ...desk.state(), fills };
    },
  ],
  ["POST", /^\/orders\/reject$/, () => ({ ok: true })],
  [
    "POST",
    /^\/settings\/auto_approve$/,
    (_m, b) => {
      desk.autoApprove = Boolean(b.enabled);
      return desk.state();
    },
  ],
  ["POST", /^\/chat$/, (_m, b) => chatTurn(b)],
  [
    "POST",
    /^\/backtest$/,
    (_m, b) => {
      strategies.get(String(b.strategy ?? ""));
      const runId = createJob(b);
      return {
        run_id: runId,
        mode: b.mode ?? "prior_data",
        strategy: b.strategy,
        ws_path: `/ws/backtest/${runId}`,
      };
    },
  ],
  [
    "GET",
    /^\/strategies$/,
    () => ({
      strategies: strategies.list().map((spec) => ({ spec, yaml: strategies.toYaml(spec) })),
    }),
  ],
  [
    "GET",
    /^\/strategies\/([^/]+)$/,
    (m) => {
      const spec = strategies.get(decodeURIComponent(m[1]));
      return { spec, yaml: strategies.toYaml(spec) };
    },
  ],
  [
    "POST",
    /^\/strategies$/,
    (_m, b) => {
      const spec = b.spec ? strategies.validate(b.spec) : strategies.fromYaml(String(b.yaml ?? ""));
      const p = strategies.save(spec);
      return { ok: true, name: spec.name, path: p, spec, yaml: strategies.toYaml(spec) };
    },
  ],
  ["GET", /^\/results$/, () => ({ results: results.names() })],
  ["GET", /^\/results\/([^/]+)$/, (m) => results.get(decodeURIComponent(m[1]))],
  [
    "GET",
    /^\/labels$/,
    () => ({
      sets: fs
        .readdirSync(labels.dir)
        .filter((f) => f.endsWith(".csv"))
        .map((f) => f.slice(0, -4)),
    }),
  ],
  [
    "GET",
    /^\/labels\/([^/]+)$/,
    (m) => ({ set: m[1], rows: labels.read(decodeURIComponent(m[1])) }),
  ],
  [
    "POST",
    /^\/labels\/([^/]+)$/,
    (m, b) => {
      const set = decodeURIComponent(m[1]);
      const rows = labels.save(set, b.row ?? {});
      return { ok: true, rows, path: path.join(labels.dir, `${set}.csv`) };
    },
  ],
  ["GET", /^\/settings\/models$/, () => models.settings(offline)],
  [
    "POST",
    /^\/settings\/models$/,
    (_m, b) => {
      models.update(b);
      if (b.offline != null) offline = Boolean(b.offline);
      return models.settings(offline);
    },
  ],
  ["GET", /^\/rubric$/, () => rubric],
  ["GET", /^\/reviews\/queue$/, () => ({ items: reviewQueue() })],
  ["GET", /^\/notes$/, () => ({ notes })],
  [
    "POST",
    /^\/reviews\/generate$/,
    (_m, b) => ({
      added: Math.min(Number(b.count ?? 5), 5),
      total: reviewQueue().length,
      produced_by: b.stub ? "stub/template" : "fake/fake-model",
    }),
  ],
  [
    "GET",
    /^\/connections$/,
    () => ({
      projectx: {
        configured: false,
        user: null,
        account: null,
        source: null,
        execution_enabled: false,
        live_feed: false,
      },
      claude: { installed: false, binary: null },
    }),
  ],
  [
    "POST",
    /^\/export\/labels$/,
    () => {
      const scores = labels.read("review_scores");
      const qs = labels.read("rag_questions");
      return {
        ok: true,
        path: results.write("labels_summary", {
          review_scores: scores.length,
          rag_questions: qs.length,
          caption: `${scores.length} reviews scored and ${qs.length} research questions written.`,
        }),
      };
    },
  ],
  [
    "POST",
    /^\/settings\/offline$/,
    (_m, b) => {
      offline = Boolean(b.enabled);
      return { enabled: offline };
    },
  ],
];

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url ?? "/", `http://127.0.0.1:${PORT}`);
  res.setHeader("access-control-allow-origin", "*");
  res.setHeader("access-control-allow-headers", "content-type");
  if (req.method === "OPTIONS") {
    res.writeHead(204).end();
    return;
  }
  const send = (status, body) => {
    res.writeHead(status, { "content-type": "application/json" });
    res.end(JSON.stringify(body));
  };
  try {
    const body = req.method === "POST" ? await readBody(req) : {};
    for (const [method, re, fn] of routes) {
      const m = re.exec(url.pathname);
      if (m && method === req.method) return send(200, await fn(m, body, url));
    }
    send(404, { detail: "Not Found" });
  } catch (e) {
    if (e instanceof HttpError)
      send(e.status, { error_code: e.code, message: e.message, context: {} });
    else send(500, { error_code: "E_INTERNAL", message: String(e?.message ?? e), context: {} });
  }
});

const wss = new WebSocketServer({ noServer: true });

function streamMarket(ws) {
  ws.send(JSON.stringify({ type: "state", state: desk.state() }));
  const fn = (bar) => ws.readyState === ws.OPEN && ws.send(JSON.stringify({ type: "bar", bar }));
  desk.listeners.add(fn);
  ws.on("close", () => desk.listeners.delete(fn));
}

function streamBacktest(ws, runId, url) {
  const req = jobs.get(runId);
  if (!req) {
    ws.send(
      JSON.stringify({
        run_id: runId,
        seq: 0,
        kind: "error",
        payload: { error_code: "E_DATA_MISSING", message: "unknown backtest run" },
      }),
    );
    ws.close();
    return;
  }
  const events = backtestEvents(runId, req);
  const speed = Number(url.searchParams.get("speed") ?? req.speed ?? 1);
  const nBars = events.filter((e) => e.kind === "bar").length;
  const delay = nBars ? (PACE * 1000) / speed / nBars : 0;
  let i = 0;
  let closed = false;
  ws.on("close", () => (closed = true));
  const step = () => {
    while (!closed && i < events.length) {
      const ev = events[i++];
      ws.send(JSON.stringify(ev));
      if (ev.kind === "bar" && delay > 0) return void setTimeout(step, delay);
    }
    if (!closed) ws.close();
  };
  step();
}

server.on("upgrade", (req, socket, head) => {
  const url = new URL(req.url ?? "/", `http://127.0.0.1:${PORT}`);
  const bt = /^\/ws\/backtest\/([^/]+)$/.exec(url.pathname);
  if (url.pathname !== "/ws/market" && !bt) {
    socket.destroy();
    return;
  }
  wss.handleUpgrade(req, socket, head, (ws) => {
    if (bt) streamBacktest(ws, decodeURIComponent(bt[1]), url);
    else streamMarket(ws);
  });
});

seed();
setInterval(() => desk.tick(), BAR_MS).unref();
server.listen(PORT, "127.0.0.1", () => {
  process.stdout.write(`${JSON.stringify({ event: "listening", port: PORT, data_dir: DATA })}\n`);
});
const quit = () => server.close(() => process.exit(0));
process.on("SIGTERM", quit);
process.on("SIGINT", quit);
