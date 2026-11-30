# iLoveQuantSlop: unified PRD

Course project title: "Can an LLM Read the Market?" (MIS 556, Group 8). App name: iLoveQuantSlop.
Read with `docs/STYLE.md` (code and writing rules) and `docs/TESTING.md` (how tests are written and audited). Where this file and an older doc disagree, this file wins.

## 1. What we are building

An Electron desktop app over a Python backend for one instrument, MNQ (micro Nasdaq-100 futures). It does three things:

1. Desk: a live MNQ chart from ProjectX, an assistant chat (Claude or Gemini) that reads the chart, drafts bracket limit orders, and sends them to a Topstep practice or Combine account after a human click or a human-set auto-approve policy.
2. Backtest: replay any saved strategy on prior Databento data, or on Monte Carlo sessions, drawn on the same chart in about 10 seconds with visible orders, fills and stop/target zones.
3. Results: the five-test evaluation of whether the LLM's calls beat a coin flip after costs, plus retrieval and agent evaluations, written as artifacts the report reads.

The research question and the four midterm tests do not change. The app is the instrument the tests run in.

## 2. Hard rules (also in STYLE.md)

- No lookahead. Nothing after a window's end time reaches a prompt, a feature or a strategy decision.
- Statistics, fills, P&L and backtests are code. The LLM never computes a reported number. It may only call tools and narrate their output.
- Orders: limit plus bracket only from the assistant. Human "Approve limit", or auto-approve when the human turned it on, calibrated confidence is at or above the threshold, the guardrail passes, the daily cap is not hit, and the account is not live funded.
- Live order sending needs `TSX_ALLOW_EXECUTION=1` and an account of kind practice, combine or xfa. Live funded accounts are refused in code.
- Never committed: `.env`, raw bars, fills, account ids. Real trades are anonymized before any model sees them and go to Claude only.
- Machine-readable first: every CLI command writes JSON lines to stdout, progress to stderr, and a run folder under `artifacts/`.

## 3. Repository layout and owners

```
src/ilqs/core/       contracts, settings, logging, errors, artifacts, seeds      (lead, done)
src/ilqs/data/       loaders, continuous contract, sessions, windows, features    (agent: data-sim)
src/ilqs/sim/        intrabar path, fill model, broker sim, backtester, Monte Carlo (agent: data-sim)
src/ilqs/strategy/   YAML spec io, safe expression engine, seed strategies         (agent: data-sim)
src/ilqs/llm/        providers, registry, cache, rate limit, prompts, checks, calibration (agent: llm)
src/ilqs/rag/        corpus, chunking, embeddings, BM25, fusion, rerank, cited answers  (agent: llm)
src/ilqs/agents/     assistant orchestrator + tools, risk critic, trade reviewer, judge (agent: llm)
src/ilqs/tools/      tool registry (JSON schemas) and MCP server over the same tools (agent: llm)
src/ilqs/eval/       five tests, baselines, stats, label agreement, runner         (agent: eval)
src/ilqs/broker/     ProjectX client, paper broker, order manager, reconcile        (agent: api)
src/ilqs/guardrail/  deterministic checks, auto-approve policy                     (agent: api)
src/ilqs/api/        FastAPI app, WebSocket streams                                (agent: api)
src/ilqs/cli.py      Typer CLI `ilqs`                                              (agent: api)
src/ilqs/labels/     label schemas, CSV store, rubric                              (agent: stubs)
app/                 Electron + Vite + TypeScript UI, Playwright tests             (agent: ui)
strategies/          *.yml strategy specs                                          (agent: data-sim)
configs/             experiment YAML                                              (agent: eval)
labels/              human label CSVs                                             (Osamah)
corpus/notes/        trade-tape research notes (RAG corpus, MIT, credited)        (lead)
docs/report/         report source + checks                                       (Sruti)
tests/               pytest, mirrors src layout                                    (each agent)
```

Agents only write inside their own paths plus their own `tests/<pkg>/`. Cross-package needs go through `ilqs.core.models`; if a contract must change, the agent writes the request in `docs/DECISIONS.md` and the lead changes `core`.

## 4. Module specs

### 4.1 data (data-sim)

- `BarStore`: loads `data_local/data_upload/mnq_history_full.csv.gz` (Databento ohlcv-1m, columns t,o,h,l,c,v,instrument_id, naive UTC, 2021-01-03 to 2025-12-31) and `data_local/data/mnq_2026_raw.json` (ProjectX 1m, per contract id, 2026-08-03 to 2026-10-09). Builds a continuous front-month series by daily volume (trade-tape convention), ratio back-adjusted near rolls only. Caches Parquet in `cache/`. Returns `list[Bar]` or a Polars frame.
- `Session`: RTH 08:30 to 15:00 CT, Globex otherwise; uses `core.timeutil`.
- `WindowSampler`: stratified sample of decision points (year x time of day x volatility tercile), seeded. `Window` = bars up to and including `end`, plus the label computed from bars strictly after `end` (direction over horizon, net of cost). The label is never available to prompt builders.
- `features.py`: backward-only features (returns, ATR, EMA 20/50/100, VWAP, RSI, range position, prior-day high/low, time of day). A test proves each feature at t uses only bars at or before t.
- Splits: dev 2021 to 2024, holdout 2025, post-cutoff-for-Claude 2026 (ProjectX).

### 4.2 sim (data-sim)

- `IntrabarPath`: for a 1m bar, a seeded Brownian bridge from open to close constrained to hit high and low, sampled per second (60 points). Same seed, same path. Used to decide fill order inside a bar and to stamp fills to the second. Documented as simulated.
- `FillModel`: limit fills when the path trades through the limit (touch is not enough: price must trade one tick beyond); stops fill at the trigger or worse; no fill inside the bar that created the order; costs 2.77 ticks per round turn from `InstrumentSpec`.
- `SimBroker`: the `BrokerClient` interface over the fill model; positions, working orders, bracket OCO, flatten at session end.
- `Backtester`: runs a `StrategySpec` over bars, returns `BacktestResult` and a stream of events (`bar`, `order_placed`, `fill`, `trade_closed`) so the UI can animate it. A `speed` parameter controls pacing only when streaming.
- `MonteCarlo`: generators `random_walk` (driftless, volatility from a chosen real session) and `block_bootstrap` (resample 30-minute blocks of real 1m returns). `run(spec, runs=100, seed)` returns `MonteCarloSummary` with one run kept for display. Deterministic for a seed.
- `null_gate`: shuffled-entry null distribution for a strategy, returns p-value (port of trade-tape's idea).

### 4.3 strategy (data-sim)

- `StrategySpec` (core) saved as YAML in `strategies/<name>.yml`, loaded and validated by `strategy.io`.
- `strategy.expr`: a safe evaluator for `filters`, `entry.when` and `entry.price`. Allowed: numbers, indicator names (`close`, `open`, `high`, `low`, `ema20`, `ema50`, `ema100`, `atr14`, `vwap`, `rsi14`, `prior_high`, `prior_low`, `or_high`, `or_low`, `minute_of_day`), `+ - * /`, comparisons, `and or not`, `abs min max`, and `prev(x)` for the previous bar. Anything else raises `E_STRATEGY_INVALID`. Implemented with Python `ast` whitelisting, never `eval`.
- Seed strategies (from the user's strategy canvas): `trend_pullback`, `vwap_trend`, `noise_band`, `orb`, `prior_day`. Each with `conditions` filled in.

### 4.4 llm (llm)

- Providers implement `ilqs.llm.base.LLMProvider`:
  - `ClaudeCLIProvider`: runs `claude -p` as a subprocess with `--output-format json`, `--json-schema <schema>` when `schema_name` is set, `--model` from settings, `--append-system-prompt` for the system text. Tools: `--mcp-config` pointing at our MCP server with `--strict-mcp-config`. Parses `structured_output` / `result`. Does not accept temperature (`supports_temperature=False`).
  - `GeminiProvider`: STUB for Camden (see section 7). Until he finishes, it raises `ProviderFailure(PROVIDER_ERROR, "not implemented")` and the app hides it unless `GEMINI_API_KEY` is set.
  - `OpenAICompatProvider`: generic `/v1/chat/completions` client (works with Ollama at `http://localhost:11434/v1`). Only shown after "Add model".
  - `ProviderRegistry`: built-ins `claude`, `gemini`; `add(name, base_url, model)` persists to `cache/models.json`.
- `ResponseCache`: SQLite at `cache/llm.sqlite`, key sha256(provider, model, system, prompt, schema, temperature). Offline mode reads only the cache.
- `RateLimiter`: token bucket per provider, from settings.
- `prompts`: strategies `zero_shot`, `few_shot`, `cot`, `role` and framings `table`, `narrative`, `indicators`, built from a `Window` with delimiters and the JSON schema. Pure functions, snapshot-tested.
- `checks.numbers_check(rationale, window)`: every number in the rationale must match a computed value within one tick or be flagged (`E_HALLUCINATED_NUMBER`).
- `calibration`: isotonic regression from stated confidence to hit rate, fit on dev, applied in the app ("calibrated %"). Plus `stacker`: logistic regression on [LLM direction, confidence, features], fit on dev. Both tiny, both saved under `cache/`.

### 4.5 rag (llm)

- Corpus: `corpus/notes/*.md` (trade-tape research notes). Chunkers: fixed (500 tokens, 50 overlap), recursive (headings, then paragraphs). Embeddings: sentence-transformers `all-MiniLM-L6-v2` when installed (`.[rag]`), else a TF-IDF plus SVD fallback so tests and the app always run. Dense top-k cosine, BM25, reciprocal rank fusion, optional cross-encoder rerank, query rewrite via the LLM. `answer(question)` returns text plus cited chunk ids; claims without a supporting chunk are flagged.

### 4.6 agents and tools (llm)

- Tools (JSON schemas, one registry, exposed both to `claude -p` through the MCP server and to function-calling providers): `get_bars`, `get_indicators`, `list_strategies`, `get_strategy`, `propose_strategy` (returns a validated spec for the confirm window, does not save), `save_strategy` (only after the human confirms), `replay_strategy` (prior data), `run_monte_carlo`, `draft_order` (returns a ticket, never sends), `search_notes`, `get_position`.
- `Assistant`: one chat turn = system prompt + history + user text; the model may call tools (max 6 per turn); returns `{messages, tool_calls, ui_actions}`. `ui_actions` tell the app what to show: `{"type":"backtest","mode":"prior_data"|"monte_carlo","run_id"}`, `{"type":"ticket", ...}`, `{"type":"confirm_strategy","spec":...}`.
- Backtest mode routing: the Backtest tab has no mode buttons. `route_backtest(user_text, context)` picks `prior_data` or `monte_carlo`: explicit words win ("monte carlo", "simulate", "random" vs "replay", "history", a date); otherwise prior data when a date or session is in context, Monte Carlo when asking about robustness or distribution. Deterministic rules first, LLM only as tie-break. Tested.
- `RiskCritic`: second pass over a drafted ticket; can only make it more conservative.
- `TradeReviewer`: produces `TradeReview` for a closed trade using `get_bars` around it; stores the lesson in `cache/memory.sqlite`; later reviews retrieve similar lessons.
- `Judge`: scores a `TradeReview` with the same `ReviewScores` rubric the human rater uses (`src/ilqs/labels/rubric.md`).

### 4.7 eval (eval)

CLI: `ilqs eval run configs/<name>.yaml`. Each config names provider, sample, prompt strategies, framings, n samples. Output: `artifacts/<run_id>/` plus a curated copy in `results/<name>.json` that the app and report read.

- Net skill: hit rate and P&L after cost vs a paired coin on the same windows; Wilson CI; one-sided binomial test.
- Calibration: reliability bins, Brier, ECE, overconfidence gap.
- Self-consistency: agreement with majority and entropy over N samples.
- Framing: flip rate between framings and McNemar exact test.
- Contamination: accuracy pre vs post each model's cutoff (config holds cutoffs; Claude June 2026, Gemini to be confirmed); masked-window probe (dates removed, prices rescaled, ask the model to guess the date range).
- Baselines: coin; gradient boosting on backward features with walk-forward splits (port of trade-tape `ml_ceiling`).
- Volatility side test: next-hour realized volatility, LLM vs baseline.
- RAG: recall@k, MRR from `labels/rag_questions.csv`.
- Agents: tool-call success, steps, latency; judge vs human agreement (weighted Cohen's kappa) from `labels/review_scores.csv`.
- Holm correction across the five headline tests.

### 4.8 broker, guardrail, api, cli (api)

- `ProjectXClient`: async REST client for `api.topstepx.com` (port trade-tape's `broker.ProjectXClient` and `transport`): login with key, accounts, contracts, retrieveBars, place/cancel order, open positions/orders, trade search. Market data via the SignalR market hub when `.[live]` is installed; falls back to polling retrieveBars every second.
- `AccountGuard`: classifies the account (practice/combine/xfa/live_funded) from its name and the API's `simulated` flag; refuses live funded.
- `OrderManager`: idempotent submit by `client_id`, bracket placement, reconcile on reconnect, every action logged as an event. Works over `SimBroker` (paper) or `ProjectXClient` (live).
- `Guardrail.check(ticket, state) -> GuardrailVerdict`: max position, daily loss room, minutes to the 15:08 CT flat, limit within 0.5 ATR of last, bracket sanity, account kind, execution switch.
- `AutoApprovePolicy`: off by default; the conditions in section 2.
- API (FastAPI, `127.0.0.1:8765`): `GET /health`, `GET /bars`, `WS /ws/market` (live bars), `POST /chat` and `WS /ws/chat`, `POST /backtest` + `WS /ws/backtest/{run_id}` (animated events), `GET/POST /strategies`, `POST /orders/draft`, `POST /orders/approve`, `POST /orders/cancel_all`, `POST /orders/flatten`, `GET /state` (position, working orders, P&L, auto-approve), `GET /results/{name}`, `GET/POST /labels/{set}`, `GET/POST /settings/models`.
- CLI `ilqs`: `serve`, `bars`, `backtest`, `montecarlo`, `eval run`, `labels export`, `report check` (delegates to scripts). Every command prints JSON lines.

### 4.9 app (ui)

Electron + Vite + TypeScript, no heavy SPA framework (small typed component modules). Look: the Industry design system tokens (`app/src/styles/industry.css`, dark variant): Barlow / Barlow Condensed, square hairline frames, single steel-blue accent `#749dc4`, up `#5ea3e0`, down `#e8913a`, TP zone `#3fb37f` at 16% alpha, SL zone `#e5484d` at 14% alpha. No course references in the UI.

- Shell: tabs Desk, Strategies, Results, Labels, Journal. All tabs stay mounted (hidden, not destroyed). A bottom live-orders bar on every tab: price, position, working orders, day P&L, auto-approve state, Cancel all, Flatten. Main process owns the Python backend child process (spawn on start, health check, restart on crash, kill on quit) and a single-instance lock.
- Desk: chart (TradingView Lightweight Charts v5, attribution logo on) with a Live | Backtest switch. Backtest view animates replay or Monte Carlo from the WebSocket stream; target and stop drawn as translucent green and red boxes from entry to exit; entries and exits marked; fills stamped to the second. Right side: assistant chat, Copilot-like: model pill (Claude, Gemini; "+ Add model" opens a small form for OpenAI-compatible/Ollama), settings gear, message list, inline cards (signal, order ticket with Approve limit / Reject, backtest summary), two suggested prompts ("Replay a strategy", "Run Monte Carlo"), a 3-line composer, auto-approve switch. The chat area flexes to fill height.
- Strategy confirm window: when the assistant proposes a strategy, a modal shows a schematic (entry, stop, target, filters in plain words), the YAML, and Confirm / Edit / Discard. Confirm saves via `POST /strategies`.
- Strategies tab: list and edit the YAML specs, run a backtest.
- Results tab: one panel per test from `results/*.json`, each with a "What this means" caption.
- Labels tab (for Osamah): two tabs. Review scores: shows one `TradeReview`, five 1 to 5 scales (same rubric as the judge), note, Save and next. Research questions: question text and checkbox list of notes. Every save writes one row via the API to `labels/*.csv`, rows sorted by id, LF endings, so each save is a one-line git diff. Export button writes `results/labels_summary.json`.
- Layout must flex from 1280x720 to 2560x1440 and stay usable at 1024 wide.
- Offline mode switch in settings (wired, off by default).

## 5. Data and licensing

Raw Databento and ProjectX data stay in `data_local/` (gitignored). Only aggregate results are committed. trade-tape notes are copied into `corpus/notes/` with attribution (MIT, same author).

## 6. Acceptance (definition of done for tonight)

- `uv run pytest` green; `uv run ruff check` and `ruff format --check` clean; mypy strict clean on `core`, `sim`, `guardrail`, `llm.base`.
- `cd app && npm test` (Playwright) green: app boots, backend health ok, tabs switch without losing chart state, replay animation completes and shows trades, Monte Carlo shows a summary, strategy confirm saves a YAML, labels save a row, layout checks at 1280x720, 1920x1080 and 1024x768.
- `ilqs backtest --strategy trend_pullback --date 2025-03-14` and `ilqs montecarlo --strategy trend_pullback --runs 100 --seed 7` print JSON lines and write artifacts.
- `ilqs eval run configs/smoke.yaml --provider fake` writes all result files.
- Test audit report in `docs/TEST_AUDIT.md` with every finding fixed or justified.

## 7. Teammate stubs

Each stub has: the file, the interface to implement, a docstring that explains the task in plain English, a failing or skipped test that turns green when done, and a "how to check your work" command.

- Camden, `src/ilqs/llm/providers/gemini.py`: implement `GeminiProvider(LLMProvider)` with the `google-genai` SDK: `_call` (structured output via `response_schema`, temperature supported, function calling for tools), 429 handling via `ProviderFailure(RATE_LIMITED)`, `list_models()`. Done when `tests/llm/test_provider_contract.py` passes for gemini with a key set (`ILQS_TEST_GEMINI=1 GEMINI_API_KEY=... uv run pytest tests/llm -k gemini`) and `ilqs eval run configs/pilot.yaml --provider gemini` writes a run. Also confirm the model id and knowledge cutoff and record them in `docs/DECISIONS.md`.
- Sruti, `docs/report/`: `report.md` with the six required sections and appendix, each section headed by a comment listing which docstrings (`Report:` sections) and `results/*.json` feed it; `AI_ACKNOWLEDGEMENTS.md` (which AI tools were used for what, in the citation style the syllabus asks for); `make report` builds the PDF with pandoc; `scripts/check_report.py` checks page count, font size and margins. Done when the check passes and the contribution statement is drafted for the team to approve.
- Osamah, the Labels tab: score 20 trade reviews and write 20 research questions in the app. His rubric is identical to the judge's so agreement can be measured. Done when `labels/review_scores.csv` and `labels/rag_questions.csv` each have 20 valid rows (`uv run pytest tests/labels`).

## 8. Timeline

Tonight: everything in section 6. Mon Dec 1: real runs (pilot, then full) with the user's keys. Tue Dec 2: results into the app and slides. Thu Dec 3: present. Dec 11: final report and PPT.
