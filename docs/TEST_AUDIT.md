# Test audit

Auditor: independent test-audit agent (wrote none of the code). Date: 2026-11-30.
Scope: tests/data, strategy, sim, llm, rag, tools, agents, eval, labels, report, tests/conftest.py and each package conftest. Out of scope this pass: api, broker, guardrail, cli, app and their tests.

## Source bug fixed (src change)

**src/ilqs/sim/fills.py, `FillModel.stop`.** A stop that went live mid-bar with price already through it filled at its trigger, not at the worse market price. In a bracket whose entry gapped through both the limit and the stop at the open, the protective stop then filled one second later at the trigger, above the market: a `stop_loss` exit booked a profit (entry 19 990, stop exit 19 995, +17.23 ticks net). PRD 4.2 says stops fill "at the trigger or worse". Minimal fix: at the first live second the stop fills at the worse of trigger and that second's path price (for a resting order that second is the open, so behavior there is unchanged). Guarded by `test_fills.py::test_stop_going_live_mid_bar_already_through_fills_at_that_price` and `test_broker.py::test_gap_through_limit_and_stop_exits_next_second_below_the_trigger`. No other src file was changed by this audit. (Other agents edited sim/backtest.py, sim/montecarlo.py, strategy/engine.py, agents/models.py and labels/store.py during this pass; those diffs are not the auditor's.)

## Counts

- Test functions reviewed: 466 (538 collected cases with parametrize).
- Removed outright: 0. Rewritten: 10 (one of them replaced under a new name). Added: 37.
- After: 503 functions, 579 collected cases in scope. Full suite: 695 passed, 15 skipped.

## Findings (file::test, problem, fix or justification)

### Shared conftest and fixtures
- tests/conftest.py::settings, real_data_dir: ruff E501 (line too long) and PT022 (yield with no teardown). Fixed: reformatted, `return`.
- tests/tools/tools_fakes.py::MemoryStore and tests/agents/conftest.py::MemoryStrategies: the same in-memory strategy store copied into two packages. Fixed: one `MemoryStrategies` in tests/conftest.py behind a `memory_strategies` fixture; both packages use it.
- tests/agents/conftest.py::FakeRunner vs tests/tools/tools_fakes.py::ScriptedRunner: similar shape, different job (fixed summary with a run id built from the call vs replay of scripted events, including a missing summary). Justified: not a copy.
- tests/agents/conftest.py::ListBars vs tests/tools/tools_fakes.py::ListBarSource: deliberately different (the tools one ignores the range so the test proves the tool filters). Justified.
- Helper constants (T0, GLOBEX_OPEN) repeated in sim_helpers, llm_helpers, data and strategy conftests: constants, not fixture code; helper modules cannot import a conftest. Justified.
- Test file names that do not mirror src one to one (test_bar_store, test_signal_engine, test_strategy_io, test_labels_*): pytest runs in rootdir mode without package `__init__` files, so basenames must be unique across packages (data/store vs labels/store). Justified. tests/eval has `__init__.py` because eval/experiments/test_calibration.py shares a basename with llm/test_calibration.py.
- Seeds: every random input goes through `seeded("name")`, `bars_factory(seed_name=...)` or `rng(...)` with a name; frames are lru-cached. No change needed.

### sim
- test_fills.py::test_trade_pnl_is_net_of_round_turn_cost: asserted the constant `MNQ.cost_ticks_round_turn == 2.77` (implementation constant). Fixed: removed; the hand-worked 17.23 ticks already fails if the cost changes.
- test_fills.py::test_stop_gapped_through_fills_at_the_open (and the pnl test): pulled `bars_factory` only for a timestamp. Fixed: use T0.
- test_fills.py::test_stop_never_fills_better_than_its_trigger: did not check the fill point is at or after `start` (the limit twin did). Fixed: added.
- test_fills.py: no test for a gapped resting limit, a mid-bar limit or stop, adverse tick rounding, bracket leg ordering, or short-side P&L; 8 of 14 fill mutants survived. Fixed: 9 tests added, including a hypothesis property that re-derives the winning bracket leg from the raw path.
- test_broker.py: no test called `account`, `cancel` or `on_bar` (mutmut: "no tests"); cancel counts, average price, stop entries, new-day flatten, close_out timestamps and pending orders on flatten were unchecked. Fixed: 11 tests added.
- test_null_gate.py::test_future_peeking_entries_get_a_small_p_value, test_entries_timed_to_lose_get_a_large_p_value: one random walk used as proof of a statistical claim. Fixed: fixture parametrized over three named walks; the p-value bound is commented.
- test_null_gate.py::test_null_gate_rejects_empty_input: took the walk fixture it does not need. Fixed: builds its own walk so it runs once.
- test_montecarlo.py: tolerances derived in comments from n (gambler's ruin rate, 3 SD bands, SE of an SD estimate). Checked by hand. No change.
- test_backtest.py, test_intrabar.py: behavior-level and able to fail. No change.

### data
- test_windows.py::test_sample_spreads_across_time_of_day_and_volatility: the comment promised 10 windows per stratum but the test only counted 9 distinct keys, and it recomputed tercile cut points on the sample rather than the candidates, so a broken quota could not fail it. Fixed: rewritten as test_sample_takes_an_equal_quota_from_every_stratum (exact 10 per stratum, remainder goes to the first stratum, sorted, unique).
- test_windows.py::test_label_direction_must_beat_the_round_turn_cost: no boundary case. Fixed: a move of exactly the cost is FLAT both ways.
- test_windows.py::test_splits_follow_the_study_design: no year-end boundaries. Fixed: 2025-12-31 holdout, 2026-01-01 post_cutoff.
- test_windows.py: `realized_vol`, `candidates`, `trailing_vol` and `time_bucket` had no direct test (mutmut: "no tests" for time_bucket). Fixed: hand-worked geometric series for realized vol, candidates checked against an independent restatement with the scalar session rules (two warmup settings so each bound binds), trailing vol against a direct sum, bucket edges, strata buckets, and "more than exist returns each candidate once" (catches sampling with replacement).
- test_features.py, test_sessions.py, test_continuous.py, test_resample.py, test_frame.py, test_bar_store.py: property tests for lookahead present as TESTING.md requires; hand values stated. No change.

### strategy
- test_expr.py::test_chained_comparison_and_boolean_logic: could not tell `a < b < c` from `a < b and a < c`. Fixed: added a case where only the correct chaining is false.
- test_expr.py: `<=`, `>=`, `!=`, unary minus, `prev` of a condition, boolean constants, the length and node limits and the error context were untested (11 of 21 mutants survived). Fixed: 5 tests added.
- test_seed_strategies.py, test_signal_engine.py, test_strategy_io.py: behavior-level, causal property test present. No change.

### llm
- test_calibration.py::test_stacker_learns_to_follow_a_skilled_llm: tolerance 0.06 had no derivation. Fixed: derivation in a comment (binomial SE 0.0115 at about 1500 calls per side, 0.06 is about 5 SE, three named seeds).
- test_claude_cli.py::test_subprocess_runner_raises_on_timeout: uses a real 0.3 s subprocess timeout. Justified: it is the runner's one job, there is no sleep, and the busy loop is bounded by the timeout.
- test_gemini.py contract tests skip without ILQS_TEST_GEMINI: intended (no network by default). No change.
- Other llm tests use fake runners and transports and check translation and failure mapping, not echoes. No change.

### rag
- test_retriever.py::test_real_corpus_retrieval_finds_hand_labeled_notes: floors (recall 4/6, MRR 0.5) set one miss below a measured baseline. Justified: marked slow, baseline and margin documented, reads the corpus read-only.
- Other rag tests use hand-worked values (RRF, recall, MRR) or structural checks. No change.

### tools
- test_catalog.py::test_search_notes_passes_query_and_k_through: part of it reads back the fake's own reply. Justified: the assertion that matters is the recorded call arguments; the readback checks the handler wraps rather than drops the hits.
- test_catalog.py, conftest.py: switched to the shared `memory_strategies` fixture.

### agents
- test_assistant.py::test_backtest_action_carries_mode_run_id_and_strategy and test_judge.py::test_judge_returns_scores: compare against values the fake produced. Justified: they test wiring (run id and review id carried to the UI action and result) and the judge test also runs strict score parsing.
- conftest.py: uses the shared `memory_strategies` fixture.
- test_reviewer.py::test_pre_trend_reads_direction_from_bars_before: one seed per direction, but drift 2.0 against sd 0.5 makes the sign structural, not statistical. Justified.

### eval
- test_stats.py: every function checked against SciPy, statsmodels, scikit-learn or hand values. Gaps: bootstrap percentile level, seed reproducibility, empty and all-NaN bootstrap, kappa input errors. Fixed: 4 tests added (the percentile test uses an analytic uniform reference with a tolerance derived from 20 000 replicates).
- experiments/test_net_skill.py::test_coin_is_paired_on_the_traded_windows: expected value uses `coin_direction`, which is code under test. Justified: the property is pairing on the same windows; the coin itself is tested separately for fairness and determinism.
- test_runner.py: repeats the CONFIGS path from eval/conftest.py. Justified: the module-scoped smoke fixture cannot use the function-scoped `config_named`.
- test_baselines.py, test_agreement.py, test_sources.py: null AUC tolerance derived (Mann-Whitney SE, 3 seeds); sklearn references. No change.

### labels
- test_label_files.py::test_repo_label_file_is_valid and test_repo_label_set_reaches_target_rows: read the committed labels/ folder. Justified: read only; the second skips with a count until 20 rows exist.
- Other label tests use the `settings` and tmp fixtures and hand-written CSV text. No change.

### report
- conftest.py::check_report registers the script in `sys.modules`. Justified: dataclasses resolve annotations through it; session scoped.
- Tests draw PDFs with known geometry and assert measured values with stated tolerances. No change.

## Mutation testing

mutmut 3.9 runs here but was impractical: 1821 mutants on 2 cores at about 12 per minute (over 2 hours). A partial run (121 mutants checked, original tests) reported 19 survivors, 10 timeouts caused by CPU contention, and 33 "no tests" (SimBroker.account, cancel, on_bar; windows.time_bucket). The survivors were equivalent or cosmetic (Cohen's kappa weight scaling, `obs -= 1` and `zip(strict=...)` changes that cancel in the normalized ratio, error message text) except two real ones in `SimBroker.cancel_all` (pending state not set to done; open count `n = 2`), both now covered.

Targeted manual mutants were then run instead: one change per mutant, applied in a copy of the tree under /tmp, each run against the original tests (git HEAD) and the audited tests, `-m "not slow"`, then restored. The repo src was never mutated in place. Old: 48 of 85 caught. New: 84 of 85 caught; the one survivor is equivalent.

| Mutant | Change | Caught before | Caught after | Action |
| --- | --- | --- | --- | --- |
| F1 | limit fills on a touch | yes | yes | none needed |
| F2 | buy limit gap fills at worse of open/limit | yes | yes | none needed |
| F3 | sell limit gap fills at worse of open/limit | no | yes | added test |
| F4 | mid-bar limit gets the open price | no | yes | added test |
| F5 | limit fill point ignores start offset | yes | yes | none needed |
| F6 | buy stop gap fills at better of open/trigger | no | yes | added test |
| F7 | stop needs to trade past trigger | yes | yes | none needed |
| F8 | stop rounds to nearest tick, not adverse | no | yes | added test |
| F9 | mid-bar stop ignores the price at its first live second (reverts the src fix) | no | yes | added test; guards the fix |
| F10 | target wins when both legs fill | no | yes | added test |
| F11 | adverse rounding direction swapped | no | yes | added test |
| F12 | cost added instead of subtracted | yes | yes | none needed |
| F13 | pnl ignores side | no | yes | added test |
| F14 | pnl_usd ignores qty | yes | yes | none needed |
| B1 | order fills in its creation bar | yes | yes | none needed |
| B2 | resubmit creates a second order | yes | yes | none needed |
| B3 | cancel_all counts one leg per open bracket | yes | yes | none needed |
| B4 | cancel_all leaves pending entries working | yes | yes | none needed |
| B5 | balance ignores realized P&L | no | yes | added test |
| B6 | average price divided by signed qty | yes | yes | none needed |
| B7 | new trading day does not flatten | no | yes | added test |
| B8 | flat_by exclusive | yes | yes | none needed |
| B9 | flatten leaves pending entries | no | yes | added test |
| B10 | exit may fill in the entry second | no | yes | added test |
| B11 | market entry fills at the close | no | yes | added test |
| B12 | session-end flatten at close not open | yes | yes | none needed |
| B13 | cancel allowed on an open bracket | no | yes | added test |
| B14 | close_out stamped at first second | no | yes | added test |
| S1 | Wilson centre term wrong | yes | yes | none needed |
| S2 | binomial test excludes k | yes | yes | none needed |
| S3 | McNemar one-sided | yes | yes | none needed |
| S4 | McNemar uses max(b, c) | yes | yes | none needed |
| S5 | two-proportion wrong tail | yes | yes | none needed |
| S6 | ECE unweighted | yes | yes | none needed |
| S7 | reliability bins left-closed | yes | yes | none needed |
| S8 | calibration-in-the-large one-sided | yes | yes | none needed |
| S9 | entropy in nats | yes | yes | none needed |
| S10 | Holm without monotonicity | yes | yes | none needed |
| S11 | Holm as Bonferroni | yes | yes | none needed |
| S12 | permutation p without add-one | yes | yes | none needed |
| S13 | permutation ties not counted | yes | yes | none needed |
| S14 | bootstrap one-sided quantiles | no | yes | added test |
| S15 | norm_ppf tail sign flipped | yes | yes | none needed |
| S16 | kappa linear weights | yes | yes | none needed |
| S17 | overconfidence sign flipped | yes | yes | none needed |
| S18 | Brier absolute error | yes | yes | none needed |
| S19 | bootstrap ignores seed | no | yes | added test |
| W1 | move equal to cost is directional | no | yes | added test |
| W2 | cost in ticks not points | yes | yes | none needed |
| W3 | label looks one bar past horizon | no | yes | added test |
| W4 | realized vol drops first return | no | yes | added test |
| W5 | realized vol ignores gaps | no | yes | added test |
| W6 | window one bar too long | yes | yes | none needed |
| W7 | window shows the next bar | yes | yes | none needed |
| W8 | horizon may cross sessions | yes | yes | none needed |
| W9 | horizon may leave RTH | yes | yes | none needed |
| W10 | no vol warmup | yes | yes | none needed |
| W11 | trailing vol k+1 returns | no | yes | added test |
| W12 | time bucket edges right-closed | no | yes | added test |
| W13 | remainder quota dropped | yes | yes | none needed |
| W14 | time_bucket right-closed | no | yes | added test |
| W15 | 2024 counted as holdout | yes | yes | none needed |
| W16 | sampling with replacement | no | yes | added test |
| W17 | lookback history check dropped | no | yes | added test |
| E1 | minus is plus | yes | yes | none needed |
| E2 | division floors | yes | yes | none needed |
| E3 | <= is < | no | yes | added test |
| E4 | >= is > | no | yes | added test |
| E5 | != is == | no | yes | added test |
| E6 | NaN counts as true | yes | yes | none needed |
| E7 | prev() looks one bar ahead | yes | yes | none needed |
| E8 | prev() of a boolean looks ahead | no | yes | added test |
| E9 | chained comparison compares to the first operand | no | yes | added test |
| E10 | and/or swapped | yes | yes | none needed |
| E11 | unary minus ignored | no | yes | added test |
| E12 | not ignored | yes | yes | none needed |
| E13 | keyword arguments allowed | no | no | equivalent: ast.keyword is not in the node whitelist, so keywords are refused anyway |
| E14 | max arity not enforced | yes | yes | none needed |
| E15 | source length limit raised tenfold | no | yes | added test |
| E16 | node limit raised tenfold | no | yes | added test |
| E17 | booleans accepted as numbers | no | yes | added test |
| E18 | min and max swapped | yes | yes | none needed |
| E19 | abs is identity | yes | yes | none needed |
| E20 | error loses the expression | no | yes | added test |
| E21 | unknown names allowed | yes | yes | none needed |

## Verdict per package

- sim: weakest before the audit (fills 8 of 14, broker 7 of 14 mutants missed) and hid a real fill bug. Now strong: all fill and broker mutants caught, bracket ordering checked by an independent property test.
- data: lookahead properties were solid; sampler internals (candidates, realized vol, quotas) were thin (9 of 17 mutants missed). Now covered with independent restatements.
- strategy: safety refusals were well tested, arithmetic and comparison operators less so. Now every operator and limit is pinned.
- eval: strongest package; every statistic has an independent reference. Small bootstrap gaps closed (2 of 19 mutants missed before).
- llm: good. Fake runners and transports, failure mapping as data, tolerances now all derived.
- rag: good. Hand-worked fusion and metric values; real-corpus test is a documented regression floor.
- tools: good. Safety rules (never send, never self-confirm) tested through the real registry. Fake store de-duplicated.
- agents: good. Critic has a hypothesis property that risk never widens; a few wiring tests compare against fake output, justified above.
- labels: good. File-level validation and one-line-diff guarantees tested on tmp trees.
- report: good. Measurements checked on generated PDFs with known geometry.

## Commands run

- `python -m pytest -q` (full suite): 695 passed, 15 skipped.
- `ruff check` and `ruff format --check` on tests/conftest.py and the ten scoped folders: clean.
- `mypy src/ilqs/sim/fills.py`: clean.
- `mutmut run` (copy under /tmp, stopped after 121 of 1821 mutants), then the manual mutant harness: 85 mutants, results above.
- `pytest --cov` on the scoped packages: 94 % line coverage; the only modules under 75 % are sim/runner.py (thin wiring, 0 %), rag/rerank.py (optional model path) and tools/mcp_server.py (stdio entry point).

# Second pass

Auditor: independent test-audit agent, second pass (wrote none of the code). Date: 2026-11-30.
Scope: tests/guardrail, tests/broker, tests/api, tests/integration, tests/app, the Playwright suite in app/tests/e2e, and app/tests/mock-backend as it affects test validity.

## Source bug fixed (src change)

None. `git diff --stat src` and `git diff --stat app/src` are empty. Two behaviors found while strengthening tests are reported below for the lead, not fixed, because they are design choices in other agents' packages.

## Counts

- Python test functions reviewed: 131 (139 collected cases). Playwright tests reviewed: 16.
- Removed: 1. Rewritten: 8 (2 pytest, 6 Playwright, one of them split in two). Added: 21 pytest functions (22 cases) and 1 Playwright test.
- After: 151 functions, 160 collected cases in pytest scope; 17 Playwright tests. Full suite: 724 passed, 15 skipped.

## Findings (file::test, problem, fix or justification)

### guardrail
- Required properties (TESTING.md): `test_live_funded_is_always_refused` and `test_execution_switch_off_always_blocks_a_live_venue` (test_guardrail_checks.py) and `test_auto_approve_fires_only_when_every_condition_holds` (test_auto_approve_policy.py) exist and are real: each draws the other inputs freely (side, size, stop width, time over a whole week, ATR including None, P&L, can_trade, paper flag, account kind, cap usage) and asserts the verdict and the failing check by name. Mutants G21, G22, G23, P1, P4, P6 confirm they fail when the rule is removed. No change.
- test_guardrail_checks.py: no boundary tests. 17 of 28 check mutants survived: every `<=` could become `<`, the 200-tick stop cap, the take-profit tick grid, the order-type rule, a zero ATR, a market ticket's infinite risk, the daily 15:08 to 17:00 gap, Friday evening and Sunday before the reopen, and `from_settings` ignoring the settings. Fixed: 14 tests added (exact-boundary passes, just-past-boundary refusals, the three closed windows at times only that rule shuts, a stop-entry ticket, a market ticket, and one test that each standard limit comes from settings). The loss-room boundary uses a hand-worked risk of $21.385, which is exact in binary floating point.
- test_guardrail_checks.py::test_guard_state_defaults_to_a_live_venue: took `make_state` without using it and imported inside the test. Fixed.
- test_auto_approve_policy.py: a missing account, the CT-day key of the daily counter and the reset on a new day were unchecked (P7, P9, P11 survived). Fixed: 3 tests added; the UTC-midnight case records at 10:00 CT and 23:30 CT on the same CT day.
- test_auto_approve_policy.py::test_settings_threshold_and_cap_are_used: reads back the two attributes. Justified: it fails if `from_settings` swaps or drops either value.
- conftest.py: session-scoped builder functions, a passing baseline varied one field at a time. Sound. No change.

### broker
- test_account_guard.py: a name spelled `LIVEFUNDED` with an express marker read as XFA under A4, and a row without `canTrade` was never checked (A5). Fixed: one parametrize case (now six) and one test.
- test_order_manager.py: `cancel_all` and `flatten` were never shown to be gated (O5, O6); a broker rejection could poison the id so a retry is refused as a duplicate (O10), and the `rejected` event was unchecked (O13); `reconcile` position was unchecked (O11). Fixed: 3 tests added. The reconcile test fills a real `SimBroker` limit with a bar, so the expected (1, 20 000) is hand-worked, not echoed from a fake.
- test_order_manager.py, lock: `submit` holds an RLock so two concurrent clicks cannot both reach the broker. Not tested: a deterministic test needs one thread blocked inside the broker while a second waits on the lock, and proving the second is waiting needs a timed wait. Justified gap; idempotency itself is covered (O1 to O3).
- test_projectx_broker.py::test_satisfies_the_broker_protocol: `isinstance` on a runtime-checkable Protocol only checks method names. Justified: it fails if a method is renamed or dropped, which is the plausible bug.
- test_projectx_client.py, test_market_stream.py: fake gateway on `httpx.MockTransport`, fake clock whose `sleep` advances time, no network or real sleeps. No change.

### api
- test_api_desk.py::test_auto_approve_releases_a_calibrated_ticket: passes `calibrated_confidence` in the POST body. Justified as a test, but see Notes for the lead: the HTTP route lets any caller supply the calibrated value.
- test_tool_wiring.py::test_get_indicators_returns_backward_features_from_the_desk_bars: `ind["close"] == out["last_close"]` compares two fields of one output. Justified: the assertions that matter (`as_of` before `end`, 120 bars used, named indicators present) are independent.
- test_api_backtest.py::test_bar_delay_spreads_pace_over_bar_events_only: exact float equality on deterministic arithmetic (10/4, 10/4/5). Allowed.
- test_api_desk.py::test_fake_mode_comes_from_settings_not_the_environment: mutates `settings`. Justified: the fixture is function scoped.
- test_cli.py, test_contract.py, test_api_content.py: write only under `settings` paths, check files and events. No change.

### integration
- test_desk_end_to_end.py::test_health_ok: duplicate of test_api_desk.py::test_health_reports_offline_components with weaker assertions. Removed.
- conftest.py::make_client enters and exits each TestClient by hand. Justified: a factory fixture that opens several clients per test and closes them all in teardown.
- test_warmup.py::test_seed_strategy_trades_on_a_week_of_synthetic_sessions: parametrized over the five seed strategies. Justified: five different strategies, not a seed grid.
- test_fake_chat_routing.py, other end-to-end tests: real tools, guardrail and sim broker behind the fake provider. No change.

### app (pytest wrapper)
- tests/app/test_playwright_suite.py: writes app/test-results/report.json. Justified: that folder is gitignored (app/.gitignore) and the file is the suite's own report.

### Playwright (app/tests/e2e)
- No `waitForTimeout`, no CSS-path locators for anything that has a role or label. Two locators are not role based, both justified: `host.locator("canvas")` (a canvas has no role) and the `[data-panel]` scan in layout.ts (a layout probe, not an interaction).
- flows.spec.ts, replay test: `data-zones` counts zones held in memory, so it stayed above zero when the zones primitive drew nothing (mutant U1 below survived). Fixed: `watchZonePaint` in fixtures.ts wraps `fillRect` before the run and counts rectangles painted on the Backtest chart's canvases in the take-profit and stop-loss colors; the test now requires both.
- flows.spec.ts, tab-switching test: the probe was a DOM attribute, which survives `cloneNode`, and `data-bars` is an attribute too, so a re-created chart passed (U2 survived). Fixed: `markNode`/`hasMark` tag the chart host and its canvas with a JS property (lost on clone or re-creation), and the bar count must keep growing after the tabs are visited (the fake feed streams a bar a second, so this waits on state, not time).
- flows.spec.ts::draftAndApprove: took the last ticket card before the new one rendered (a second draft in one test clicked the old, disabled card), and did not show that drafting alone sends nothing. Fixed: waits for the card count to grow, reads the broker's working count before the click and requires exactly one more after it. The Approve test also checks the order's source is `ai_approved` (the human click, not auto-approve).
- flows.spec.ts, "Cancel all and Flatten clear the working orders": never clicked Flatten. Fixed: split into a Cancel all test and a Flatten test that checks Working "None", Position "Flat", the backend state and the journal entry. (A second draft in one test is refused, see Notes.)
- flows.spec.ts, label and research-question tests: `review_id ?? trade_id ?? id` and `relevant_note_ids ?? relevant_notes` matching any slug accepted the mock's loose schema. Fixed: exact `review_id` and `question_id`, and `relevant_note_ids` must equal the id of the box that was ticked. The app sends `review_id` and `question_id` itself, so this holds on the mock too.
- flows.spec.ts, replay test: `Date.now() - started > 5000`. Justified: pacing is the behavior under test, it is a lower bound only, and it is not a wait.
- layout.spec.ts: an empty overflow list was vacuous if a tab rendered no `data-panel` element, and a page-level scroll was not checked. Fixed: each tab must render its named panels (`visiblePanels`), and the document must not scroll in either direction.
- app/tests/mock-backend: the default backend is the real FastAPI app in fake-provider mode whenever `.venv/bin/ilqs` exists (it does here), so the mock only runs with `ILQS_E2E_BACKEND=mock`. Its label store writes an `id` column the real store does not; the tightened assertions use only the columns the app sends, so they hold on both. No change to the mock.

### Playwright mutants

Each was applied to app/src, rebuilt, run against the original (git HEAD) and the audited spec, then restored; `git diff --stat src` in app/ was empty after each.

| Mutant | Change | Caught before | Caught after | Action |
| --- | --- | --- | --- | --- |
| U1 | zones primitive draws nothing (replay draws no trade box) | no | yes | paint check added |
| U2 | returning to Desk clones the desk view (chart re-created, attributes kept) | no | yes | JS-property probe and live bar growth |
| U3 | ticket card shows "Working at broker" without calling approve | yes | yes | broker count check added anyway |
| U4 | desk chart column min 760px (overflows only at 1024x768) | yes | yes | none needed |
| U5 | composer min-width 330px (overflows only at 1024x768) | yes | yes | none needed |

## Mutation testing (Python)

Same harness as the first pass: one change per mutant in a copy of the tree under /tmp (src imported from the copy via PYTHONPATH), run against the original tests (git HEAD) and the audited tests with `-m "not slow"` over tests/guardrail, broker, api and integration, then restored. The repo src was never mutated. Old: 36 of 64 caught. New: 62 of 64 caught; the two survivors are equivalent.

| Mutant | Change | Caught before | Caught after | Action |
| --- | --- | --- | --- | --- |
| G1 | checks.py: max position exclusive | no | yes | added test |
| G2 | checks.py: position ignores side | yes | yes | none needed |
| G3 | checks.py: position ignores open qty | yes | yes | none needed |
| G4 | checks.py: profit enlarges loss room | yes | yes | none needed |
| G5 | checks.py: loss room exclusive | no | yes | added test |
| G6 | checks.py: risk ignores cost | yes | yes | none needed |
| G7 | checks.py: market ticket risk zero | no | yes | added test |
| G8 | checks.py: min minutes exclusive | no | yes | added test |
| G9 | checks.py: Friday after flat open | no | yes | added test |
| G10 | checks.py: daily 15:08-17:00 gap open | no | yes | added test |
| G11 | checks.py: Sunday before reopen open | no | yes | added test |
| G12 | checks.py: flat day may be a weekend | no | no | equivalent: every path into a weekend is already shut, so the flat day is never a weekend |
| G13 | checks.py: limit band exclusive | no | yes | added test |
| G14 | checks.py: zero ATR accepted | no | yes | added test |
| G15 | checks.py: missing quote passes | yes | yes | none needed |
| G16 | checks.py: non-limit type allowed | no | yes | added test |
| G17 | checks.py: target tick grid unchecked | no | yes | added test |
| G18 | checks.py: max stop unchecked | no | yes | added test |
| G19 | checks.py: min stop exclusive | no | yes | added test |
| G20 | checks.py: can_trade ignored | yes | yes | none needed |
| G21 | checks.py: LFA allowed | yes | yes | none needed |
| G22 | checks.py: switch off passes | yes | yes | none needed |
| G23 | checks.py: paper flag inverted | yes | yes | none needed |
| G24 | checks.py: switch check not in standard set | yes | yes | none needed |
| G25 | checks.py: limit-near check not in standard set | yes | yes | none needed |
| G26 | checks.py: flat time ignores settings | no | yes | added test |
| G27 | checks.py: max position ignores settings | no | yes | added test |
| G28 | checks.py: loss limit ignores settings | no | yes | added test |
| P1 | policy.py: enabled ignored | yes | yes | none needed |
| P2 | policy.py: threshold exclusive | yes | yes | none needed |
| P3 | policy.py: None confidence passes | yes | yes | none needed |
| P4 | policy.py: guardrail verdict ignored | yes | yes | none needed |
| P5 | policy.py: cap off by one | yes | yes | none needed |
| P6 | policy.py: LFA auto-approved | yes | yes | none needed |
| P7 | policy.py: missing account auto-approved | no | yes | added test |
| P8 | policy.py: counter never resets | yes | yes | none needed |
| P9 | policy.py: counter keyed on UTC day | no | yes | added test |
| P10 | policy.py: from_settings starts enabled | yes | yes | none needed |
| P11 | policy.py: add never resets on new day | no | yes | added test |
| A1 | account_guard.py: unknown simulated flag trusted | yes | yes | none needed |
| A2 | account_guard.py: no live name rule | yes | yes | none needed |
| A3 | account_guard.py: unknown name is practice | yes | yes | none needed |
| A4 | account_guard.py: LIVEFUNDED spelling missed | no | yes | added test |
| A5 | account_guard.py: missing canTrade defaults true | no | yes | added test |
| A6 | account_guard.py: missing account allowed | yes | yes | none needed |
| A7 | account_guard.py: paper needs the switch | yes | yes | none needed |
| A8 | account_guard.py: switch never checked | yes | yes | none needed |
| A9 | account_guard.py: gate skips account check | yes | yes | none needed |
| A10 | account_guard.py: EXPRESS name unknown | yes | yes | none needed |
| A11 | account_guard.py: XFA before practice | no | no | equivalent for known names: no Topstep account name format carries both a practice and an express marker |
| O1 | order_manager.py: no idempotency check | yes | yes | none needed |
| O2 | order_manager.py: sent id not remembered | yes | yes | none needed |
| O3 | order_manager.py: duplicate not flagged | yes | yes | none needed |
| O4 | order_manager.py: submit not gated | yes | yes | none needed |
| O5 | order_manager.py: cancel_all not gated | no | yes | added test |
| O6 | order_manager.py: flatten not gated | no | yes | added test |
| O7 | order_manager.py: dropped inverted | yes | yes | none needed |
| O8 | order_manager.py: reconcile forgets dropped ids | yes | yes | none needed |
| O9 | order_manager.py: reconcile does not adopt | yes | yes | none needed |
| O10 | order_manager.py: rejected id remembered | no | yes | added test |
| O11 | order_manager.py: reconcile ignores position | no | yes | added test |
| O12 | order_manager.py: block not logged | yes | yes | none needed |
| O13 | order_manager.py: reject not logged | no | yes | added test |
| O14 | order_manager.py: was_sent always false | yes | yes | none needed |

## Notes for the lead (not fixed; other packages)

- src/ilqs/tools/catalog.py::draft_order: the client id is a hash of the ticket fields, so after a ticket is sent (even if later cancelled) the assistant cannot draft the same prices again in that process: the desk answers E_DUPLICATE_ORDER. Found when a Playwright test drafted twice. The chat card also shows the code twice ("E_DUPLICATE_ORDER: E_DUPLICATE_ORDER: ticket already sent").
- src/ilqs/api/schemas.py::DraftRequest accepts `calibrated_confidence` from the caller, and `Desk.draft` uses it in place of the fitted calibrator. The assistant path calibrates its own stated confidence, but any HTTP client on the desk port can claim a calibrated value and, with auto-approve on, release a ticket. Worth restricting to the calibrator.
- src/ilqs/broker/order_manager.py::reconcile adopts working orders with the client id as their broker order id, so a later duplicate submit reports the client id as `broker_order_id`. Display only.

## Verdict per package

- guardrail: the required safety properties were real, but the limits had no boundary tests (17 of 28 check mutants and 3 of 11 policy mutants survived). Now every rule and limit is pinned at its edge.
- broker: classification and the gate were well tested; the order manager's gating of cancel and flatten, rejection handling and reconcile position were not. Now covered.
- api and integration: good end-to-end coverage through the real guardrail and sim broker; one duplicate removed.
- Playwright: flows covered the right things but two of the four required guarantees (trade box drawn, chart not remounted) could not fail. Now each fails on its mutant.

## Commands run

- `python -m pytest -q` (full suite): 724 passed, 15 skipped.
- `ruff check` and `ruff format --check` on tests/guardrail, broker, api, integration, app: clean. `mypy src/ilqs/guardrail`: clean.
- `cd app && npm run typecheck && npm run lint && npm test`: clean; 17 passed.
- Python mutant harness: 64 mutants, results above. Playwright mutant harness: 5 mutants, results above.
