# Testing

Suites: pytest for Python, Playwright for the Electron app. Both must be green before a merge.

## pytest rules

- Layout mirrors `src/`: `tests/sim/test_fill_model.py` tests `src/ilqs/sim/fill_model.py`.
- Shared fixtures live in `tests/conftest.py`; package-specific ones in `tests/<pkg>/conftest.py`. Do not copy fixture code between files.
- Seeds: use the `seeded("name")` factory or `bars_factory(seed_name=...)`. Data is built lazily and cached per session. Prefer a few named seeds over a large `parametrize` grid. Parametrize only when the cases are genuinely different behaviors, and keep it under about six cases.
- Each test checks one behavior and its name says which: `test_stop_fills_at_trigger_or_worse`, not `test_fill_2`.
- Every test must be able to fail on a plausible bug. Ask: "what change to the code would make this fail?" If the answer is "none", delete it.
- Banned:
  - asserting a mock returns what it was told to return;
  - computing the expected value with the code under test;
  - exact float equality on stochastic output (use tolerances justified in a comment, or check a property);
  - one lucky seed presented as proof of a statistical property (use several named seeds or an analytic expectation with a tolerance derived from n);
  - `time.sleep`, wall-clock time, network access, writing into the repo tree.
- Property tests (hypothesis) are required for: no lookahead in windows and features; fill model (a stop never fills better than its trigger, a limit never fills worse than its price); bracket orders (exactly one of target or stop closes the position); guardrail (live funded is always refused, execution switch off always blocks).
- Statistics are checked against independent references: SciPy (`binomtest`, `contingency` McNemar), statsmodels (Wilson interval), or hand-worked textbook values written in the test with their source.
- Markers: `slow`, `needs_data` (skips without the local extract), `network` (never runs by default).

- pytest is the suite of record. `pytest -m slow` also runs the Playwright UI suite through `tests/app/test_playwright_suite.py`, so one command covers both.

## Playwright rules (app/tests)

- Launch the real Electron app with `_electron.launch`, backend in `ILQS_PROVIDER=fake` mode so no keys or network are needed.
- Viewports: 1280x720, 1920x1080, 1024x768. At each, assert no element overflows its panel, the chat composer is visible, and the live-orders bar is visible.
- Flows: tab switching keeps the chart and working orders; replay completes and shows at least one trade box; Monte Carlo shows a summary card; strategy confirm writes a YAML; a label save writes one CSV row; Approve limit on a ticket reaches the paper broker.
- Use role and label locators, not CSS paths. No fixed waits; wait on visible state.

## How the build agents are tested (orchestration)

Code written by one agent is never accepted on that agent's word.

1. Contract first. The lead writes `ilqs.core` and `ilqs.llm.base` before any agent starts. Agents build against those types, so integration mismatches show up as type errors, not runtime surprises.
2. Each build agent must leave its package with ruff clean and its own tests green, and must report the exact commands it ran.
3. The lead reruns those commands from a clean environment (`uv sync`, full `pytest`, `ruff`, `mypy`) before committing an agent's work. A claim of "tests pass" without a rerun counts as untested.
4. A separate test-audit agent, which wrote none of the code, reads every test file against the rules above, mutation-tests the core modules (`mutmut` on `sim/fill_model.py`, `guardrail/`, `eval/stats.py`, `data/windows.py`, `strategy/expr.py`), and writes `docs/TEST_AUDIT.md`. Each finding is fixed or justified in writing.
5. A separate verification agent clones the repo fresh, follows the README from zero, runs both suites, and drives the main flows in the app with Playwright, saving screenshots to `app/test-results/` for a human to look at.
6. Direct channels. Each agent has a name and gets direct messages from the lead (status checks, contract changes, fix requests) and can message the lead when blocked. A shared board (`.coord/BOARD.md`, not committed) records every interface an agent publishes or needs, so one agent never guesses another's API. The lead resolves conflicts there before code lands.
7. Integration tests (`tests/integration/`) exercise the API end to end with the fake provider and the sim broker: chat turn with a tool call, backtest stream, order approve, labels save.
