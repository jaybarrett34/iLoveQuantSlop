# 26. 🛑 ADVERSARIAL AUDIT — DO NOT TRADE

An agent was tasked with auditing every note and evaluator for surviving errors.
It found seven CRITICAL issues. **I verified the worst five myself. All confirmed.**

**Standing conclusion: `bot.py` must not place a live order until C3, C4 and C5
are fixed, and the file's claims must be corrected before any of them are used
to justify a decision.**

> ✅ **C1 and C2 are now FIXED and VERIFIED — see `research/27-tranche-correction.md`.**
> Tranche discipline is structural (every evaluator defaults to `explore`;
> the full range needs `allow_contaminated=True`; `tests/test_sh_lab_tranche.py`
> fails on regression). Both tables below reproduce to two decimals. `27` also
> settled **M14** (the spec's characterization table was the PRE-clock-fix run)
> and identified C2's `bot.py`-explore row as hold=11 **plus** the spurious
> flatten — without it that row is +3.28 / t=+2.02.
> **Requirement 5 below is superseded**: the corrected rule's figure is
> **t = +2.55 on explore against a 3.13 ceiling** — still below, and the
> supporting "strongest in 2024–25" argument is retracted (`27` §27.2).
> **C3, C4, C5 remain open.**
>
> ⚠️ **§26.8's XFA numbers are also CONTAMINATED** — the crossover table in
> §26.8b, the $666 / $1,474 EVs, the MAE ablation and `results/xfa_sweep.json`
> all came from `payout_lab.trade_days_mae()` on the full 2021–2025 range.
> `payout_lab` now defaults to `explore`, so re-runs will differ (the pinned
> Combine goldens moved, e.g. flat-1 P(pass) 0.264 → 0.262, flat-3 0.516 →
> 0.576). Not re-derived — `27` was scoped to the short-horizon line — but the
> §26.8b conclusion is qualitative ("the optimum flips across the edge range we
> cannot rule out") and `27` §27.5 lowers the edge estimate, which pushes toward
> the *large-size, first-door* branch rather than away from it.

---

## C1 🛑 The validate and vault tranches were spent months ago

Every claim of "validate tranche: UNSPENT" is **false**, and has been since
`research/21-short-horizon.md`.

`short_horizon.bars()` loads `data/mnq_5m_continuous.json` with **no tranche
filter** — verified, source inspected. Range 2021-01-04 → 2025-12-31. `sh_lab`
and `payout_lab` both build on it. So the candidate, the 74-variant short-horizon
search, and the 468-variant adversarial battery all ran across validate *and*
vault. `combine_lab`/`strategy_lab` do respect `EXPLORE_END`; the short-horizon
line — the only surviving lead — never did.

| Tranche | n | net | t |
|---|---|---|---|
| Explore 2021–24 | 1,387 | +4.31 | **+2.55** |
| Validate 2025 Q1–3 | 266 | +6.56 | **+1.01** |
| **Vault 2025 Q4** | 76 | +7.12 | **+0.60** |
| Full (as reported) | 1,729 | +4.78 | +2.71 |

**There is no clean read left for this candidate.** "5/5 years positive" must
become "4/4 explore years"; "strongest in 2024–25 rather than decaying" is an
in-sample statement about data that was swept. The plan in `22` §22.6 —
*"freeze it, then spend validate"* — **is not available.**

## C2 🛑 The headline t=2.71 describes a rule nothing implements

`sh_lab` has no flatten rule; the spec mandates one. `bot.py` exits 12 bars
after the *signal* bar = 11 after entry, one bar earlier than the backtest.

| Rule actually evaluated | n | net | t |
|---|---|---|---|
| `sh_lab` as reported | 1,729 | +4.78 | +2.71 |
| + spec's flatten | 1,729 | +4.17 | +2.40 |
| `bot.py`'s hold | 1,793 | +3.89 | +2.28 |
| **Spec's rule, explore only** | **1,387** | **+3.45** | **+2.09** |
| **`bot.py`'s rule, explore only** | **1,436** | **+2.77** | **+1.77** |

Own-search ceiling at 100 trials is 2.53. **At t = 1.77–2.09 the candidate does
not clear even its own bar** — the single strongest claim in `STRATEGY_SPEC`.

## C3 🛑 The flatten rule is a timezone error costing 13% of the edge

Verified: `harness/session.py` correctly stores **CT** (15:05/15:08/15:10 CT,
i.e. 16:05/16:08/16:10 ET). `STRATEGY_SPEC` and `bot.py` re-labelled 15:05 as
**ET** — an hour early.

**The real deadline never binds.** RTH ends 16:00 ET = 15:00 CT, before
Topstep's 15:10 CT close. The spurious rule truncates the last ~55 minutes of
every session, costing t 2.71 → 2.40, net −13% — and `research/25-exploration-session.md` §25.6 measured
**62% of signals firing 13:00–15:00 ET**, exactly the window it cuts.

`bot.py` also feeds machine-local naive `datetime.now()` into `session_state()`,
which reads it as CT. At most one of those is right.

## C4 🛑 The governor cannot see the limit that kills accounts

- `equity` is read from the broker **once at startup** and thereafter only
  adjusted by locally computed realized P&L. **Never re-queried, never marked to
  market.** While a position is open the loop `continue`s, so floor and room
  checks run on a stale number. `research/05-topstep-constraints.md` §5.2: the MLL is evaluated on
  *unrealized* P&L continuously. **That check does not exist.**
- `Governor.day` is set to `None` in `__init__` and **never assigned again**.
  `day_pnl` accumulates across sessions, so the mandatory $500 DLL becomes a
  lifetime latch — once cumulative realized P&L hits −$500 the bot flattens
  every loop forever.
- P&L tracking **charges no fees** → equity drifts optimistic $1.22/round turn.
- `held` compares timestamps **as strings** — the exact bug `research/11-integration-indicators-and-api.md` §11.4
  documents and `_to_dt()` exists to prevent.

## C5 🛑 The slippage measurement measures the wrong thing

`bot.py` sets `intended = cur["c"]` (signal bar close). The backtest reference is
`ent["o"]` (next bar open). So logged "slippage" = execution slippage **plus the
close-to-open gap**, signed *with* the trade.

**For a momentum rule, genuine continuation books as worse slippage** — biasing
the measurement toward the ">3 ticks → STOP" halt precisely when the edge is
real. The entire stated purpose of the first 60 trades is compromised.

## C6/C7 — two more reversals, verified by the auditor

- **`research/14-static-25k-recalibration.md`'s "41.6% = zero edge" is mislabelled.** That break-even was
  derived at $4.00 cost; `static_sim` runs at $1.72, so 41.6% is **+$2.28 to
  +$3.28/trade** — real drift, not zero edge. At *true* zero edge `static_sim`
  peaks at 30.7%, safely under the 33.3% ceiling. **This also means `research/19-unexplored-space.md`
  §19.2a's correction was itself wrong** — it blamed gap modelling, but no gap
  model can lift a zero-edge pass rate above the theorem.
- **`research/24-consistency-inverts-sizing.md` §24.7's "larger is better" rests on `payout_lab` v1**, which the
  file's own v2 header documents as carrying the mark-to-market bug that voided
  `exit_lab.py`. Under v2, P(paid) *falls* with size (84% at 1ct → 44% at 5ct)
  and a **zero-edge control earns most of the EV**. Sizing is unresolved.

## What the auditor could NOT break

Worth recording, because it is most of the methodology:

- Optional-stopping ceiling arithmetic — correct
- The verified $1.22 cost model — confirmed verbatim against primary source
- Every DSR / noise-ceiling / power calculation recomputed — **methodology
  right, only the trial-count inputs disagree**
- Every `$25K Static` parameter, the MLL mechanics, the LFA ban, VPN rules,
  rate limits — all confirmed against `help.topstep.com`

## The pattern

Six of seven criticals are the same shape: **a number computed correctly in one
context, then carried into another where it does not apply.** Cost basis ($4 vs
$1.72), timezone (CT vs ET), price reference (close vs next open), account
(Combine vs XFA), data range (explore vs full), model version (v1 vs v2).

Not one is a mathematical error. Every one is a **context error** — which is
exactly what `research/24-consistency-inverts-sizing.md` §24.4 identified as this project's dominant failure mode,
and it has now happened six more times.

## Required before any live order

1. Fix C3 — flatten at 16:05 ET (= 15:05 CT); make every clock an explicit
   `ZoneInfo` conversion.
2. Fix C4 — re-query equity and unrealized P&L every loop; reset `day_pnl` on
   the Topstep trading-day boundary; deduct fees; use `_to_dt()`.
3. Fix C5 — `price_intended` must be the open of the bar the order is submitted
   into, matching the backtest.
4. Rewrite `STRATEGY_SPEC`'s expected-behaviour table — measured values are
   win rate **49.4%**, wins **+51.6** / losses **−40.9**, sign-test **z = −0.51**,
   sd **73 pts**, 60-trade band **±$1,137**.
5. Restate every headline as the explore-tranche figure under the implemented
   rule: **t ≈ 1.8–2.1, below its own noise ceiling.**

---

## 26.8 The XFA agent found the SAME bug class, independently — third time

Tasked with optimising the XFA phase, it first found `run_xfa()` broken in two
ways:

1. **The Combine's $1,000 static floor was being applied inside the XFA**
   (`state["equity"] + pnl <= FLOOR` with `equity = START + bal`). Wrong limit
   entirely; the $2,000 MLL was only reachable in $500 DLL-sized steps.
2. **No intraday adverse excursion.** A trade that went −$600/ct against you and
   closed +$800/ct booked +$800/ct at any size. Measured MAE is −$86/ct mean,
   −$243/ct at p5, and **30% of trades exceed −$100/ct**.

**That is the third independent discovery of the mark-to-market bug** — after
`exit_lab.py` (retracted in `19` §19.2) and `combine_lab` v1. Ablation shows
what it was worth: without MAE enforcement EV climbs monotonically to **$993 at
12ct**; with it, EV peaks at **$666 at 8ct** and 20ct collapses to $512.
`24` §24.7's "larger size wins, EV 7–15×" was inflated ~⅓ at the top and its
peak sat above the real one.

It also verified against primary source that **the XFA MLL is trailing** —
starts at −$2,000, trails EOD balance, locks at $0 once balance reaches $2,000.
`payout_lab` had it static.

### 26.8a The consistency rule is *exactly* scale-invariant — a clean proof

Measured with limits removed: P(consistency ok | 10 days) = **4.81% / 4.95% /
4.52%** at 1 / 3 / 8 contracts; median ratio **0.878 / 0.879 / 0.884**.

Multiplying every day by *n* changes neither the max nor the total, so the
ratio is invariant. **There is no route-conditional sizing to find.** This
independently confirms `24` §24.7's retraction with a stronger reason than
§24.7 gave — and the standard door supplies **70–90% of payouts at every size**,
so the consistency rule rarely binds at all.

### 26.8b 🎯 The honest headline: our edge estimate sits AT the crossover

Withdrawal timing dominates every other lever (hold to $8,000 vs withdraw at
first qualification: $1,474 vs $666 EV at 2ct). But that result compounds the
in-sample drift, which this project rates ~30–40% likely to be real. Scaling
the assumed edge:

| Edge realised | flat 3ct | flat 8ct | 1ct hold $8k | 2ct hold $8k |
|---|---|---|---|---|
| **0.00 (zero)** | $368 | **$454** | $389 | $418 |
| 0.25 | $405 | **$500** | $600 | $572 |
| 0.50 | $435 | $559 | **$879** | $770 |
| 1.00 | $507 | $666 | **$1,581** | $1,249 |

**At ≤25% of the in-sample edge the optimum is *size big, take the first door,
exit in ~8 sessions* — a pure variance play on a free option. At ≥50% it is
*size small, compound, hold to the cap*.**

**Our own edge estimate (30–40%) sits exactly at the crossover.** That, not
either policy, is the honest answer — the optimal XFA policy is undetermined
until the edge question is resolved, and it flips direction across the range we
cannot rule out.

Least-regret point if forced to choose blind: **2ct holding to ~$6,000** —
$1,275 at full edge, $572 at quarter edge, never worse than half the leader in
either regime, at 59% ruin.

### 26.8c How the XFA differs from the Combine, structurally

The Combine is a **bounded race**: $1,000 room, $2,000 target, 63 sessions,
hard ceiling P(pass) = 33.3% at zero edge. Every lever is about surviving to a
fixed target before a fixed clock.

The XFA is a **free option on a $0 account**. No target, functionally no clock.
The binding constraint moves from the profit target to the **withdrawal
threshold**. And crucially: **optimal size is not monotone in the edge
assumption** — the Combine's optional-stopping ceiling makes size a survival
question at any edge, while the XFA's uncapped upside makes small size correct
if the edge is real and large size correct if it is not.

⚠️ **EV as specified ignores replacement cost.** A dead XFA means buying and
passing another Combine (~63 sessions, $57–165). At 55–70% ruin that is not a
rounding error, and no policy above prices it.

---

## 26.9 C1/C2 FIXED — and the corrected numbers remove the candidate's best argument

Tranche discipline is now **structural, not conventional**:
`bars(tranche="explore")` is the default; `"all"` raises without
`allow_contaminated=True`; the 2026 holdout raises without `unseal_holdout=True`.
Threaded through all seven entry points. `tests/test_sh_lab_tranche.py` inspects
every signature and fails if any default leaves `"explore"` —
**mutation-verified** (reverting the default fails 4 tests).

Verified myself: `bars("all")` refuses, holdout refuses, sha256
`ff9cab292daf37dd` still matches the LOCK.

### The corrected table

| Rule | Tranche | n | net | t |
|---|---|---|---|---|
| ~~as reported~~ | full (contaminated) | 1,729 | +4.78 | ~~+2.71~~ |
| **as corrected** | **explore** | **1,387** | **+4.31** | **+2.55** |
| + spurious flatten | explore | 1,387 | +3.45 | +2.09 |
| `bot.py`'s 11-bar hold | explore | 1,436 | +3.28 | **+2.02** |

C1 and C2 were **verified exactly, not corrected** — every figure reproduces.
Since C3 established the flatten is a timezone bug that never binds, **2.55 is
the corrected rule's number; 2.02 is what the shipped bot measures.**

### M14 settled — by attribution

The spec's characterization (50.1% / +64.3 / −56.1 / z=+0.13 / sd 87)
reproduces *exactly* under `require_clean_hist=False` on the full range — i.e.
it is the **pre-clock-fix** run. **The spec paired a post-fix headline with a
pre-fix characterization.**

Honest explore figures: **50.5% win rate, wins +47.4 / losses −39.6,
sign-test z = +0.35, sd 63.0, 60-trade band ±$976** (not ±$1,350).

### 🛑 The finding that matters most

Explore-only per-year net:

```
2021  +2.45  #########
2022  +9.13  ####################################   <- PEAK
2023  +3.42  #############
2024  +3.42  #############
```

`research/21-short-horizon.md` argued this candidate was credible **because** it was *"strongest in
2024–25 rather than decaying, unlike every other candidate which concentrated
in 2022 and died."*

**On clean data the peak is 2022 — the exact signature of every dead
candidate.** The distinguishing feature was reading 2025, which had been swept.
That was its single strongest *qualitative* support and it does not survive.

### Where it stands

At the **649 mechanically-logged short-horizon trials**, the ceiling is **3.13**
and the candidate sits at **2.55** (DSR 0.281). It clears only if charged 100
trials — a count the project's own ledger contradicts — and then by 0.02.

**It is not refuted.** 4/4 explore years positive, net +4.31. But it is below
every defensible trial count, and the reason it looked special is gone.

The agent also corrected `topstep-research-state.md`, which still claimed
"validate STILL UNSPENT" and carried the t=2.71 headline — it would have
re-propagated C1 into the next session from a file no test guards.
