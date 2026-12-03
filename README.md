# iLoveQuantSlop

An MNQ trading desk that asks one question honestly: can an LLM read the market?

MIS 556 (Generative AI for Business), University of Arizona, Fall 2026, Group 8. Report and slides title: "Can an LLM Read the Market?"

## What it does

- **Desk.** A live MNQ chart from ProjectX and an assistant (Claude or Gemini) that reads it, drafts bracket limit orders, and sends them to a Topstep practice or Combine account only after a human click, or under an auto-approve policy the human turns on. Live funded accounts are refused in code.
- **Backtest.** Replay any saved strategy on prior Databento data, or on Monte Carlo sessions, drawn on the chart in about 10 seconds with visible orders, fills to the second, and translucent stop and target zones. The assistant picks prior data or Monte Carlo from the conversation.
- **Strategies.** Describe a strategy in plain English. The assistant turns it into a YAML spec, a confirm window shows it, and only a human confirm saves it to `strategies/`.
- **Results.** A five-test evaluation of whether the model's calls beat a paired coin after costs (net skill, calibration, self-consistency, framing, contamination), plus retrieval and agent evaluations.
- **Labels.** A plain form where a human rater scores trade reviews with the same rubric the AI judge uses.

The model never computes a reported number and never sends an order on its own. Statistics, fills and backtests are code.

## Quick start

```bash
uv sync --all-extras                 # Python 3.11+
cp .env.example .env                 # defaults to fake mode: no keys needed
ILQS_PROVIDER=fake uv run ilqs serve # backend on 127.0.0.1:8765, no keys, no network
cd app && npm ci && npm run dev      # Electron app (it can also start the backend itself)
```

Real data is not in the repo. Put the Databento extract at `data_local/data_upload/mnq_history_full.csv.gz` and the ProjectX 2026 bars at `data_local/data/mnq_2026_raw.json` (see `docs/PRD.md` section 4.1).

Keys, only for live use: `GEMINI_API_KEYS=k1,k2` in `.env` (chat and voice rotate over them); Claude runs through the `claude` CLI on your plan; the ProjectX key goes in the macOS keychain (service `ilqs-projectx`, set it with Connections > Connect TopstepX or `uv run python -m ilqs.broker.credentials connect`) or `TSX_KEY`. Sending orders also needs `TSX_ALLOW_EXECUTION=1`.

## Commands

Every command prints JSON lines to stdout and writes a run folder under `artifacts/`.

```bash
uv run ilqs backtest --strategy trend_pullback --date 2025-03-14
uv run ilqs montecarlo --strategy trend_pullback --runs 100 --seed 7
uv run ilqs eval run configs/smoke.yaml --provider fake
uv run pytest                        # Python suite
uv run pytest -m slow                # also runs the Playwright UI suite
make report                          # build the report PDF (pandoc)
```

## Docs

- `docs/PRD.md`: the spec. `docs/STYLE.md`: code and writing rules. `docs/TESTING.md`: how tests are written and audited.
- `docs/TEAM.md`: what each teammate owns and how to do it.
- `docs/DECISIONS.md`: decisions with alternatives and reasons.

## Credits

- trade-tape (MIT, same author): research notes in `corpus/notes/`, ported broker and statistics ideas.
- Market data: Databento (CME Globex MDP3) and ProjectX (TopstepX), used under their terms and not redistributed.
- Charts: TradingView Lightweight Charts (Apache 2.0, attribution shown in the app).
- AI use is acknowledged in `docs/report/AI_ACKNOWLEDGEMENTS.md`.

Nothing here is investment advice.
