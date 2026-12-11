# iLoveQuantSlop

An MNQ trading desk that asks one question honestly: can an LLM read the market?

MIS 556 (Generative AI for Business), University of Arizona, Fall 2026, Group 8. Report and slides title: "Can an LLM Read the Market?"

## What it does

- **Desk.** A live MNQ chart from ProjectX and an assistant (Claude or Gemini) that reads it, drafts bracket limit orders, and sends them to a Topstep practice or Combine account only after a human click, or under an auto-approve policy the human turns on. Live funded accounts are refused in code.
- **Backtest.** Replay any saved strategy on prior Databento data, or on Monte Carlo sessions, drawn on the chart in about 10 seconds with visible orders, fills to the second, and translucent stop and target zones. The assistant picks prior data or Monte Carlo from the conversation.
- **Strategies.** Describe a strategy in plain English. The assistant turns it into a YAML spec, a confirm window shows it, and only a human confirm saves it to `strategies/`.
- **Results.** A five-test evaluation of whether the model's calls beat a paired coin after costs (net skill, calibration, self-consistency, framing, contamination). Retrieval and agent evaluations are built but were not scored.
- **Labels.** A plain form where a human rater scores trade reviews with the same rubric the AI judge uses.

The model never computes a reported number and never sends an order on its own. Statistics, fills and backtests are code.

## Requirements

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 22+ and npm (for the desktop app)
- macOS is the tested platform. The backend and tests also run on Linux; storing the ProjectX key in the keychain is macOS only (use `TSX_KEY` elsewhere).

## Quick start (no keys, no data)

```bash
git clone https://github.com/jaybarrett34/iLoveQuantSlop.git && cd iLoveQuantSlop
uv sync --all-extras
cp .env.example .env                  # ILQS_PROVIDER=fake: scripted model, simulated bars
cd app && npm ci && npm run dev       # opens the app; it starts the backend itself
```

Fake mode runs the whole app offline: a simulated one-bar-per-minute chart, a scripted assistant, Monte Carlo backtests and paper fills. To run only the backend: `uv run ilqs serve` (http://127.0.0.1:8765).

## What needs what

- **App, simulated chart, Monte Carlo backtests:** nothing.
- **Claude assistant:** the `claude` CLI installed and logged in (`claude`, then `/login`), and `ILQS_PROVIDER=claude`.
- **Gemini assistant and voice:** free Google AI Studio keys in `GEMINI_API_KEYS=k1,k2`, and `ILQS_PROVIDER=gemini`.
- **Live MNQ chart:** ProjectX (TopstepX) API access. Add the username and API key in the app under Connections > Connect TopstepX, or set `TSX_USER` and `TSX_KEY` in `.env`.
- **Sending orders:** ProjectX, `TSX_ALLOW_EXECUTION=1`, and a practice or Combine account. Funded (live) accounts are always refused. Every order needs a human click unless you turn on auto-approve.
- **Backtests on real prior data, the evaluation:** your own Databento MNQ 1-minute extract at `data_local/data_upload/mnq_history_full.csv.gz` (licensed, not in the repo). Without it, backtests fall back to synthetic bars.

Without ProjectX credentials the chart is simulated and no order can reach a broker.

## Commands

Every command prints JSON lines to stdout and writes a run folder under `artifacts/`.

```bash
uv run ilqs backtest --strategy trend_pullback --date 2025-03-14    # Databento data if present, else synthetic
uv run ilqs montecarlo --strategy trend_pullback --runs 100 --seed 7
uv run ilqs eval run configs/smoke.yaml --provider fake            # evaluation smoke test, no keys
uv run ilqs eval run configs/pilot.yaml                            # Claude pilot, needs claude CLI + data
uv run pytest                        # Python suite
uv run pytest -m slow                # also runs the Playwright UI suite
```

## Results

`results/pilot.json` is the 20-window Claude pilot reported in the paper (Claude Sonnet 5.5 via `claude -p`, real MNQ windows, run 2026-12-11). It is too small to detect skill; the full 300-window run (`configs/full.yaml`) and the Gemini comparison were not run. Open it in the app's Results tab or read the JSON.

## Docs

- `docs/PRD.md`: the spec. `docs/STYLE.md`: code and writing rules. `docs/TESTING.md`: how tests are written and audited.
- `docs/DECISIONS.md`: decisions with alternatives and reasons.

## Credits

- trade-tape (MIT, same author): research notes in `corpus/notes/`, ported broker and statistics ideas.
- Market data: Databento (CME Globex MDP3) and ProjectX (TopstepX), used under their terms and not redistributed.
- Charts: TradingView Lightweight Charts (Apache 2.0, attribution shown in the app).
- AI use is acknowledged in `docs/AI_ACKNOWLEDGEMENTS.md`.

Nothing here is investment advice.
