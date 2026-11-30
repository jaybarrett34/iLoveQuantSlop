# Style guide

Applies to all code, docs and UI copy in this repo.

## Code

- Python 3.11+, type hints everywhere, Pydantic v2 models for anything that crosses a boundary (API payload, LLM output, config, artifact).
- Small classes with one job. Shared behavior lives in a base class or a helper, never copy-pasted. Providers, brokers, data sources and strategies are all interfaces with swappable implementations.
- No hidden globals. Config comes from `config/*.yaml` plus `.env`, loaded once into a `Settings` object and passed in.
- Pure functions for math and stats. Anything that does I/O (network, disk, broker) sits behind an interface so tests can fake it.
- Stats are always code. An LLM never computes a number that gets reported.
- Ruff (lint and format) and pytest must pass before every commit. Mypy on `core/`.

## Docstrings

Google style. Every public class and function gets one. Modules that feed the report add a `Report:` section, which is written for the report author: what this does in plain English, which course module it demonstrates, and which artifact it produces.

```python
def flip_rate(calls_a: list[Call], calls_b: list[Call]) -> float:
    """Share of windows where two framings produced different directions.

    Args:
        calls_a: Calls under framing A, aligned by window_id.
        calls_b: Calls under framing B, same windows.

    Returns:
        Fraction in [0, 1].

    Report:
        Framing test (M2). If the model reads the market, the call should not
        depend on whether data is shown as a table or as prose. Feeds
        artifacts/<run>/framing.json and the framing chart.
    """
```

## Output contract (machine readable first)

- Every CLI command writes JSON Lines to stdout: one object per event, each with `ts`, `run_id`, `event`, and a payload. Human-readable progress goes to stderr. `--pretty` flips stdout to text.
- Every run writes `artifacts/<run_id>/`: `config.yaml` (frozen inputs), `events.jsonl`, `metrics.json`, plus any CSV tables. Charts in the app and the report read only from artifacts.
- Every LLM call is cached in SQLite, keyed by sha256(provider, model, prompt, params), and logged with tokens, latency and parse status.

## Errors and logging

- One structured logger (JSON to `logs/app.jsonl`, pretty to stderr).
- Every caught error is logged with `error_code`, `component`, `context`, and the exception. Error codes live in one enum (`E_PROVIDER_RATE_LIMIT`, `E_PARSE_SCHEMA`, `E_BROKER_REJECT`, ...).
- Failures are recorded as data, never swallowed. A failed LLM parse is a row with `status="parse_error"`, and it is counted in the results.

## Safety invariants (never break)

- No lookahead. A window's prompt never contains a bar after its end time. Enforced by a test.
- The LLM is on the loop, not in the loop. It can draft an order ticket. Only a human click submits it, and only after the deterministic guardrail passes.
- Live order submission requires `TSX_ALLOW_EXECUTION=1` and a simulated (practice, Combine or XFA) account. The app refuses LFA (live funded) accounts.
- Never committed: `.env`, raw Databento or ProjectX bars, fills, account IDs. Real trades are anonymized (account IDs dropped, timestamps shifted) before any LLM sees them, and they only go to Claude, never to Gemini's free tier.

## Scope standard (what we do and do not have)

In: MNQ only. Historical replay chart, live chart from ProjectX, LLM analyst calls (Claude and Gemini), natural-language strategy to spec to backtest, the five evaluation tests, RAG over research notes, trade-review agent, order ticket to a practice or Combine account behind a guardrail and a human click.

Out: other instruments, fine-tuning, autonomous order placement, live funded (LFA) accounts, hosted deployment, Wolfram Alpha, HFT-style anything (prohibited by Topstep).

Anything not on the In list needs a line in docs/DECISIONS.md before it is built.

## Writing (report, slides, UI)

- Plain, professional English. Short sentences.
- No em dashes. Write "about", not "~".
- Every number states its n, and its interval where one exists. Estimates are labeled as estimates.
- Cite trade-tape, Databento, CME, ProjectX, and every library and paper used. Acknowledge AI tool use, as the syllabus requires.

## Git

- Conventional Commits: `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`.
- Small commits. One owner per module (see PLAN.md) to avoid merge fights.
