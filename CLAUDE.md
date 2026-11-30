# Instructions for AI coding assistants in this repo

Read `docs/PRD.md`, `docs/STYLE.md` and `docs/TESTING.md` before changing anything. The PRD wins on conflicts.

## Run, test, lint

```bash
uv sync --all-extras
uv run ruff check . && uv run ruff format --check .
uv run mypy                      # strict on core, sim, guardrail, llm
uv run pytest                    # fast suite
uv run pytest -m slow            # adds the Playwright UI suite
cd app && npm run typecheck && npm run lint && npm test
ILQS_PROVIDER=fake uv run ilqs serve   # backend with no keys or network
```

Keep ruff, mypy and both test suites green before every commit.

## Invariants (never break)

- No lookahead: nothing after a window's end reaches a prompt, feature or strategy decision.
- The LLM is on the loop, not in the loop: it drafts limit plus bracket orders; a human click or a human-enabled auto-approve policy sends them, after the deterministic guardrail passes. Live funded accounts are refused in code.
- Statistics, fills, P&L and backtests are code. The model only narrates tool output.
- Never commit `.env`, `data_local/`, raw bars, fills or account ids. Real trades are anonymized before any model sees them and go to Claude only.

## Conventions

- Small classes with one job, DRY, type hints, Pydantic at boundaries, Google docstrings with a `Report:` section where a module feeds the report.
- Shared contracts live in `src/ilqs/core`. Change them deliberately and update every caller.
- Tests follow `docs/TESTING.md`: shared lazy fixtures in `tests/conftest.py`, named seeds, every test able to fail on a plausible bug.
- CLI output is JSON lines on stdout, progress on stderr.
- Writing: plain English, no em dashes, "about" not "~".
- Commits: Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`), small and meaningful.
