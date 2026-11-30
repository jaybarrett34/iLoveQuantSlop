# 27. Tranche Correction — every short-horizon number, re-derived honestly

Acting on `research/26-audit-critical.md` C1. Three things happened: tranche discipline was made
structural, every headline was recomputed on explore only, and the two numbers
`26` could not settle (M14's characterization table, C2's `bot.py` row) were
settled exactly.

**Nothing was evaluated on `data/SEALED_holdout_2026.json`.** It remains sealed;
its sha256 still matches the LOCK (`ff9cab292daf37dd`), and no code path in the
repo passes `unseal_holdout=True`.

*Full disclosure of data contact:* while writing the loader I read the file's
**first and last bar** to confirm its schema differs from the continuous file
(tz-aware `+00:00` timestamps vs naive UTC — the loader needed to handle both).
That is two raw OHLCV rows at the extreme ends of the range. No signal was
evaluated, no parameter was chosen, and nothing was compared against it. Under
LOCK rule 1 (no searching, sweeping, or parameter selection) the holdout is
intact, but the contact is recorded here rather than left unstated.

---

## 27.1 The fix: structural, not conventional

`short_horizon.bars()` read the whole file. An interim fix added an opt-in
`sh_lab.evaluate(end_date=...)` — but that is a *convention*, and forgetting the
keyword silently restores the bug. That is the same shape of failure `26`
identified as this project's dominant mode.

Now:

```python
bars(tranche="explore")          # DEFAULT. .. 2024-12-31
bars("validate")                 # 2025-01-01 .. 2025-09-30   SPENT
bars("vault")                    # 2025-10-01 ..              SPENT
bars("all")                      # raises ValueError
bars("all", allow_contaminated=True)     # the only way in
bars("holdout2026")              # raises RuntimeError, always
```

Threaded through `sh_lab.evaluate`, `sh_lab._bars_in`, `short_horizon.test`,
`payout_lab.trade_days`, `trade_days_mae`, `evaluate`, `evaluate_xfa` — every
one defaults to `explore` and every one gates the full range.

`tests/test_sh_lab_tranche.py::test_no_evaluator_defaults_to_full_range`
inspects each signature and fails if any default moves off `"explore"`.
Mutation-checked: reverting the default to `"all"` fails 4 tests.

The `holdout2026` tranche loads `data/SEALED_holdout_2026.json` but **refuses
without `unseal_holdout=True`**, and the test asserts only the refusal — a test
run must not consume the one clean read (LOCK rule 2).

`short_horizon.EXPLORE_END`/`VALIDATE_END` are asserted equal to
`strategy_lab`'s, so there is one boundary definition, not two.

---

## 27.2 Before / after — the headline

Rule as pre-registered: 5-min bar volume > 1.5× its trailing 12-bar
**same-session** mean → follow that bar's direction → enter at the next bar's
open → hold 12 bars. Non-overlapping. Costs 0.61 pts fees + 2 × 0.25 slip.

| Rule | Tranche | n | net | t | win % | wins | losses | sd | yrs+ |
|---|---|---|---|---|---|---|---|---|---|
| ~~as reported (`research/22-adversarial-adjudication.md`)~~ | 🛑 full | 1,729 | +4.780 | +2.71 | 49.4% | +51.6 | −40.9 | 73.4 | 5/5 |
| **as reported, corrected** | **explore** | **1,387** | **+4.311** | **+2.55** | 50.5% | +47.4 | −39.6 | 63.0 | **4/4** |
| ~~+ spec's 15:05 flatten~~ | 🛑 full | 1,729 | +4.172 | +2.40 | 50.4% | +47.9 | −40.2 | 72.3 | 5/5 |
| + spec's 15:05 flatten | explore | 1,387 | +3.449 | +2.09 | 51.4% | +43.5 | −38.9 | 61.6 | 4/4 |
| ~~`bot.py`'s hold (11)~~ | 🛑 full | 1,793 | +3.889 | +2.28 | 49.5% | +49.3 | −40.5 | 72.3 | 5/5 |
| `bot.py`'s hold (11) | explore | 1,436 | +3.281 | +2.02 | 50.6% | +44.9 | −39.3 | 61.5 | 4/4 |
| `bot.py`'s hold + flatten | explore | 1,436 | +2.770 | +1.77 | 50.6% | +42.2 | −37.7 | 59.2 | 4/4 |

**`26` C1 and C2 verified, not corrected.** Every figure in both tables
reproduces to two decimals.

### Which row is *the* number

`26` C3 established the 15:05 flatten is a **timezone error** — `harness/session.py`
stores CT, and 15:05 CT = 16:05 ET, after the 16:00 ET RTH close. **On the
corrected rule the flatten never binds.** `test_flatten_is_a_no_op_when_it_cannot_bind`
pins that. So:

> **The honest headline for the rule as specified-and-corrected is
> n = 1,387, net +4.31 pts, t = +2.55, explore tranche.**
> `bot.py` as currently written implements an 11-bar hold, which is **t = +2.02**.

The 2.09 in `26` C2 and in `STRATEGY_SPEC`'s superseded banner is the
spec-as-*written*, i.e. including the spurious flatten. It should not be quoted
as the candidate's figure — but neither should 2.55 be quoted without noting
that the shipped bot measures 2.02.

### One thing C1 did not say, and it matters

Per-year net, explore only:

```
2021 +2.45    2022 +9.13    2023 +3.42    2024 +3.42
```

`research/21-short-horizon.md` §21.2 argued the candidate was credible because it was **"strongest
in 2024–25 rather than decaying — every other candidate concentrated in 2022 and
died. That is not the signature of a mined artifact."**

The 2025 strength (+6.68) is in the swept tranche. On explore alone the profile
is **2022-concentrated**: 2021–22 gives t = +1.90 on n = 600, 2023–24 gives
t = +1.70 on n = 787. The one qualitative argument that distinguished this
candidate from every dead one before it **was an artifact of the contamination**.
Neither half of explore is significant on its own.

Also restated: **"5/5 years positive" must now read "4/4 explore years."**

---

## 27.3 `26` M14 settled — the characterization table

`STRATEGY_SPEC`'s "Expected behaviour" block claimed 50.1% / +64.3 / −56.1 /
z = +0.13 / sd ~87 / ±$1,350. The auditor measured 49.4% / +51.6 / −40.9 /
z = −0.51 / sd 73.4 / ±$1,137 and called it non-reproducing.

**Both are right about their own config. Neither is the honest number.**

| Config | n | win % | wins | losses | z | sd | 60-trade 1sd |
|---|---|---|---|---|---|---|---|
| full range, `require_clean_hist=False` | 2,975 | 50.1% | +64.3 | −56.1 | +0.13 | 87.2 | $1,352 |
| full range, clean hist (auditor) | 1,729 | 49.4% | +51.6 | −40.9 | −0.51 | 73.4 | $1,137 |
| **explore, clean hist (honest)** | **1,387** | **50.5%** | **+47.4** | **−39.6** | **+0.35** | **63.0** | **$976** |

The spec's numbers reproduce **exactly** — to one decimal on every field —
under `require_clean_hist=False` on the full range. That is the **pre-clock-fix
run from `research/21-short-horizon.md`** (n = 2,975, net +4.25, t +2.65 — the very line `sh_lab`'s
`__main__` still printed as its expected value).

> **The spec paired a post-clock-fix headline (n=1,729, +4.78) with a
> pre-clock-fix characterization (win/loss magnitudes, sd, band).** It is the
> seventh instance of `26`'s pattern: a number computed correctly in one context
> and carried into another where it does not apply. The auditor was right that
> it does not reproduce; the reason is that it describes a run the spec's own
> entry rule supersedes.

Both are pinned in `tests/test_sh_lab_tranche.py` so this cannot recur silently.

**Consequences for the spec:** the trade distribution is materially *tighter*
than advertised. sd 63.0, not 87 — so the 60-trade band is **±$976, not ±$1,350**.
That is the one correction here that moves in a helpful direction: 60 trades are
less uninformative than the spec claimed. It does not change the conclusion that
60 trades measure slippage, not edge.

### `26` C2's `bot.py`-explore row, identified

C2 listed "`bot.py`'s rule, explore only" as n=1,436, +2.77, t=+1.77. That is
hold=11 **plus** the spurious 15:05 flatten. Without the flatten it is +3.28 /
t=+2.02. The row is arithmetically right; it is labelled as `bot.py`'s rule
when `bot.py` has no flatten implemented at the ET time the spec names. Pinned.

---

## 27.4 What is left — the deflation, honestly

Explore only, corrected rule, n = 1,387, t = +2.55.

| Trials charged | What that count is | Ceiling | DSR | Clears? |
|---|---|---|---|---|
| 74 | `research/21-short-horizon.md`'s own search | 2.42 | 0.550 | yes |
| 100 | `research/22-adversarial-adjudication.md`'s "own search" | **2.53** | 0.507 | **by 0.02** |
| 468 | `22`'s adversarial battery alone | 3.03 | 0.314 | no |
| **649** | **74 + 468 + 107 logged in `results/explore_trials.jsonl`** | **3.13** | **0.281** | **no** |
| 3,200 | project ledger | 3.57 | 0.153 | no |

**649 is the defensible short-horizon trial count** — it is mechanically logged,
not remembered, and it excludes the 2,302 daily-horizon trials that searched a
different question. At 649 the ceiling is 3.13 and the candidate is at 2.55.

The 100-trial row is not a real count. It was `22`'s charitable framing before
the 468-variant battery and the 107 explore trials existed. Charging 100 today
means charging the search **less than one seventh** of what has been logged.

### Robustness on explore only

```
slip  0 tick +2.85   1 tick +2.55   2 ticks +2.25   3 ticks +1.96   4 ticks +1.66
vol-scaled slip  +2.26
hold  6:+0.67  9:+1.61  10:+1.81  11:+2.02  12:+2.55  13:+2.71  14:+2.14  18:+2.28  24:+1.04
```

Both shapes hold up qualitatively — the slippage decay is smooth, the hold
profile is a hump rather than a spike, and the peak has moved from 12 to 13,
which is what you expect if 12 was partly a full-range selection.

The `research/25-exploration-session.md` §25.6 lunch-exclusion refinement, explore only: n = 1,008,
net +5.79, **t = +2.80** against a 649-trial ceiling of 3.13. Its headline
t = 3.19 was a full-range number. It is still the best variant found; it still
does not clear.

---

## 27.5 The answer to "is anything above its noise ceiling?"

**No.**

- The corrected candidate on uncontaminated data is **t = +2.55 against a
  ceiling of 3.13** at the honest trial count. DSR 0.281.
- It clears only at ≤100 charged trials, which is a count the project's own
  mechanical ledger contradicts, and even there it clears by 0.02.
- The rule `bot.py` actually implements is **t = +2.02**, which clears nothing.
- The best refinement (`25` §25.6, lunch-excluded) is **t = +2.80** on explore,
  still below 3.13, and is post-hoc on top of that.
- The mechanism argument that most distinguished this candidate — "strongest
  recently, not 2022-concentrated" — **does not survive**. It was reading 2025,
  which was swept.
- There is no clean tranche left in 2021–2025 to appeal to. `22` §22.6's plan
  ("freeze it, then spend validate") is unavailable, as C1 said.

`research/22-adversarial-adjudication.md` was right that the effect survived a severe attack battery. That
battery was run on contaminated data, and on the clean subset the effect is
smaller (+4.31 vs +4.78), tighter (sd 63 vs 73), less consistent across time,
and below every trial count the project can defend.

**Standing conclusion: the short-horizon candidate is NOT ESTABLISHED and the
strongest positive claim available for it has weakened, not strengthened.** It
is not refuted either — t = 2.55 on n = 1,387 is a real positive point estimate
with a plausible mechanism. It is simply indistinguishable from the best of 649
tries.

### What that leaves

1. **The sealed 2026 holdout is now the only instrument that can move this.**
   53 sessions cannot establish anything (LOCK rule 5) — it can only refute. It
   is worth spending only against a spec frozen first, and only once.
2. **Slippage is still the live question, and it is now the *only* one 60 trades
   can answer.** At t = 2.55 explore / 2.02 as-shipped, a live run is an
   execution measurement, not a test of the edge. The spec already said this;
   the corrected numbers make it the *whole* justification rather than most of it.
3. Fix `26` C3/C4/C5 before any live order regardless. Those are unaffected by
   anything here.

**Honest confidence, revised: ~20–30%** that this is a real tradeable effect
after realistic slippage. Down from the spec's 30–40%, because the tranche
contamination removed the single strongest supporting argument (recent strength)
and because the honest trial count is 6.5× what `22` charged.

---

## 27.6 Numbers marked, not deleted

| Where | Old | Status |
|---|---|---|
| `STRATEGY_SPEC.md` expected-behaviour block | 1,729 fires, +4.78, sd 87, 50.1%, +64.3/−56.1, ±$1,350 | rewritten in place, old values struck |
| `research/21-short-horizon.md` §21.2 | n 3,042, +4.22, t 2.73, "5 years positive", "strongest 2024–25" | banner added |
| `research/22-adversarial-adjudication.md` §22.2/§22.3/§22.6 | 1,729, +4.78, t 2.71, 50.1%, ±deflation table | banner added |
| `research/25-exploration-session.md` §25.6 | lunch-excluded 1,236, +6.88, t 3.19 | banner added |
| `tests/test_payout_lab.py` `GOLD` | pass 0.264/0.493/0.516/0.563 | renamed `GOLD_CONTAMINATED`, still asserted under `tranche="all"` |
| `sh_lab.py` `__main__` | "expected: n~2,975 +4.25 t~2.65" | superseded line kept, honest anchor added |
| `research/26-audit-critical.md` §26.8 XFA tables, `results/xfa_sweep.json` | $666 / $1,474 EVs, MAE ablation, crossover table | banner added; **not re-derived** (out of scope) |
| `RESUME.md` headline + trial count | 1,729 / +4.78 / t 2.71, "validate UNSPENT" | struck in place, corrected |
| auto-memory `topstep-research-state.md` | same headline, "validate STILL UNSPENT" | corrected — it would have re-propagated C1 into the next session |
