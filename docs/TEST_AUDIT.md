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
