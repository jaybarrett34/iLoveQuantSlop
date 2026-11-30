# Stack

Versions and licenses are to be re-checked at install time. Pin them in `pyproject.toml` and `package.json`.

## Shape

The Electron app spawns a local Python backend and talks to it over HTTP and WebSocket on localhost. The same backend also exposes a CLI and an MCP server, so the app, scripts and Claude all use one set of tools.

```
electron (TS, Vite) ──HTTP/WS──> FastAPI backend (Python)
                                   ├─ data: Databento history (local), ProjectX bars + SignalR live
                                   ├─ llm: GeminiProvider, ClaudeCLIProvider (claude -p)
                                   ├─ tools: MCP server (same tools the app uses)
                                   ├─ eval: five tests, baselines, stats
                                   ├─ rag: research notes index
                                   └─ broker: ProjectX client (sim only), guardrail
```

## Frontend

- Electron + Vite + TypeScript.
- TradingView Lightweight Charts v5 for candles, panes, markers (LLM calls, fills) and price lines (key levels, bracket). Apache 2.0. Its license requires naming TradingView as the creator: keep the built-in `attributionLogo` on and add the NOTICE text to the About screen.
- Plain CSS or one small component library. Dark theme, color-blind-safe up and down colors.

## Backend

- uv (env and lockfile), FastAPI + uvicorn, Pydantic v2, Typer (CLI).
- Data: Polars + PyArrow (Parquet cache), NumPy. Bars: the local Databento CSVs (2021 to 2025) and ProjectX `History/retrieveBars` for 2026.
- Live: the ProjectX market hub over SignalR (`rtc.topstepx.com`). First choice is `project-x-py[realtime]` (community, async, uses signalrcore; claims full REST plus WebSocket coverage). Fallback: trade-tape's own `ProjectXClient` and `transport` for REST, plus signalrcore directly. Decide after a 30-minute spike against a practice account. Reuse trade-tape's `costs`, `session`, `stats` either way.
- Stats: SciPy, statsmodels (binomial, McNemar, Wilson CI, Holm), scikit-learn (isotonic calibration, logistic stacking, the GBM baseline).
- Logging: structlog (JSON lines).
- Storage: SQLite (LLM cache, journal, agent memory, user feedback).

## AI

- Claude via `claude -p` subprocess: `--output-format json` with `--json-schema` for structured calls, `--mcp-config` + `--strict-mcp-config` to give it only our tools, `--append-system-prompt-file` for the role and rules.
- Gemini via the official `google-genai` SDK, with function calling against the same tool registry. Model ID and cutoff confirmed with `models.list` at setup.
- MCP: the official Python MCP SDK (FastMCP) to serve our tools.
- RAG: sentence-transformers (small embedding model plus a cross-encoder re-ranker), faiss-cpu, rank-bm25.

## Quality

- pytest, ruff, mypy, pre-commit with a secret scanner (gitleaks).
- No CI requirement. Add GitHub Actions only if time allows.

## Not used

- No React-heavy SPA framework, no hosted deployment, no fine-tuning stack.
- No Wolfram Alpha. Math in strategy specs is parsed and evaluated locally (SymPy if needed), so results are reproducible and free.
