# Brief for build agents

You are one of several agents building iLoveQuantSlop in parallel, in one shared working tree. Other agents are editing other folders at the same time.

## Setup
- Repo: `/root/w/ilqs`. Python venv: `source /root/w/ilqs/.venv/bin/activate` (Python 3.12, deps installed). Node app: `/root/w/ilqs/app` (node_modules installed).
- Real data (gitignored, read only): `/root/w/ilqs/data_local/data_upload/mnq_history_full.csv.gz`, `/root/w/ilqs/data_local/data/mnq_2026_raw.json`, `/root/w/ilqs/data_local/data/all_fills.json` (real trades: never print account ids, never commit).
- Reference code (MIT, same author, read only): `/root/w/ref` (trade-tape: `src/tradetape/*.py`, `research/`, `bin/edge/`).

## Read first
`docs/PRD.md` (the spec, it wins), `docs/STYLE.md`, `docs/TESTING.md`, then `src/ilqs/core/*` and `src/ilqs/llm/base.py` (shared contracts), then whatever already exists in your folders. Earlier agents were cut off mid-task: existing code in your folders is a draft. Keep what is sound, fix what is not, finish what is missing.

## Rules
- Write only inside the paths your task names, plus `tests/<your package>/`. Do not edit `src/ilqs/core/`, `pyproject.toml`, `tests/conftest.py`, or other agents' folders. If you need a contract change or a new dependency, put the request in your final report; do not work around it with a copy.
- No git commands that write (no add, commit, stash, checkout, reset). The lead commits.
- Code: small classes with one job, DRY, type hints, Pydantic at boundaries, Google docstrings, a `Report:` section on modules that feed the report. No em dashes in prose or UI text. Machine-readable JSON lines on stdout for CLI output.
- Tests: follow `docs/TESTING.md` exactly. Use the shared fixtures (`bars_factory`, `seeded`, `fake_provider`, `settings`) and lazily built, named seeds, not big parametrize grids. Package fixtures go in `tests/<pkg>/conftest.py`. Every test must be able to fail on a plausible bug. No tautologies, no mocks asserting their own return values, no exact float equality on stochastic output, no sleeps, no network, no writing into the repo tree (use `tmp_path` / the `settings` fixture).
- Never call a real LLM, ProjectX, or any network service from tests. Use `FakeProvider` and the sim broker.

## Done means
1. `ruff check <your paths> tests/<pkg>` and `ruff format --check <same>` clean.
2. `python -m pytest tests/<pkg> -q` green, and the full `python -m pytest -q` still green.
3. For mypy-scoped packages (`core`, `sim`, `guardrail`, `llm`): `mypy` clean.

## Final report (under 250 words)
What you built (files), the exact commands you ran with their pass/fail counts, anything you could not finish, and any contract or dependency request. No code in the report.
