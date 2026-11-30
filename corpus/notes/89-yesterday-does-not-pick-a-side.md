# 89. Yesterday does not pick a side — 1,000 cells, and noise won

2026-09-08 ~22:00 CT. Asked for: a module that overfits hard to prior-day data
and draws a wide, projected OCO; and "about 1000 more tests; there may or may
not be something promising." Both delivered. The tests came first, because
their result decides whether the module is allowed a direction feature.

---

## 89.1 The 1,000 trials were nearly free, and I had been implying otherwise

Chart 8 and research/73-dsr-gate.md say every test raises the bar for every other. True. I
have been quoting it as though the cost were linear. It is not — the bar grows
like `sqrt(2 ln N)`:

| trials | required annualised Sharpe, 4y |
|---|---|
| 13,868 (before) | 2.806 |
| 14,868 (+1,000) | **2.815** |
| 50,000 | 2.956 |

**1,000 additional tests cost 0.3% on the bar.** The expensive trials were the
first few hundred; #13,869 is almost free. research/73-dsr-gate.md said this ("the damage is
front-loaded") and I still under-served it in conversation. The user's instinct
to just run more was arithmetically correct and my hesitation was not.

Ledger reconciled while here: `dsr_gate.PROJECT_TRIALS` still read 13,824,
stale by 44 (research/80-the-tick-scale-surge.md +6, research/81-yesterday-tells-you-one-thing.md +8, research/82-the-15m-lean.md +30). Now 14,868, with the
1,000 below **pre-paid** — registered before the result was seen.

## 89.2 A data defect that would have silently corrupted the study

`bracket_1m.load_rth_sessions()` drops any day with `< 300` bars and returns no
dates. All 998 surviving sessions are exactly 390 bars, so **34 real trading
days — MLK, Thanksgiving, July 4, Christmas Eve — were dropped entirely.**
Consecutive rows in that cache are therefore *not* consecutive trading days.

Any "prior day" study built on it is wrong at every one of those 34 seams, and
nothing in the file would say so. Built `data/_1m_rth_sessions_dated.npz`
carrying dates and the dropped list; pairs spanning a dropped day are excluded.
969 usable pairs from 998 sessions, 2021-01-04 .. 2024-12-31, explore only.

## 89.3 The design, pre-registered

5 prior-day features (body sign, close-position-in-range, last-hour drift,
overnight gap, close vs session median) x follow/fade x 4 stop widths
(0.25/0.50/0.75/1.00 x yesterday's range) x 5 target ratios x 5 entry minutes
= **1,000 cells**, 969 trades each. Session close is the third barrier
(research/79-the-session-boundary.md): unresolved brackets exit at 15:00 CT, they do not roll.

Pre-registered expectation: **null on direction.** Reason is the identity in
research/87-geometry-is-frequency.md — `E[gross] = P*T - (1-P)*S` with `P = S/(S+T)` is exactly 0 for every
`(S,T)`. Geometry cannot manufacture expectation. Only a real directional tilt
could, and 13,868 prior trials found none.

## 89.4 Result: the best of 1,000 real cells is unremarkable against noise

The null **permutes sessions, not signs** — see 89.4a for why the first version
was wrong. 2,000 permutations:

| | |
|---|---|
| observed max \|t\| over 1,000 cells | **3.048** |
| null median / 95th max \|t\| | **3.123** / 4.039 |
| percentile of the observed within the null | **43rd** |
| family-wise p | **0.569** |

**57% of pure-noise runs produce a more extreme best cell than the real data
did.** The observed best is not merely insignificant; it is slightly below the
middle of what noise alone delivers across a family this size.

### 89.4a The first null was over-dispersed — my error, caught in review

v1 drew ten *independent* random sign vectors. The observed family is not ten
independent rules: rows 6-10 are the exact negations of rows 1-5 (fade mirrors
follow session by session), and body / clspos / vs_median are three variants of
"did yesterday close high." The real family has roughly 3-5 independent
directions. An independent-sign null therefore produces a max over more
effective comparisons than the data ever faced, inflating it.

Direction of the error was *conservative* — it made the null look stronger, so
the NULL verdict was never at risk — but it inflated the headline: v1 read
"null median 3.199 beats the data's best 3.048," a sentence a reader would
quote. Permuting the session order instead breaks the feature->outcome link
while preserving the follow/fade mirroring and the cross-rule correlation
exactly. Median fell 3.199 -> 3.123, p 0.628 -> 0.569. Verdict unchanged; the
margin is narrower than v1 implied and the corrected framing is "43rd
percentile," not "noise won."

The most seductive cell was `lasthr/follow, entry +0m, stop 0.50x yesterday's
range, target 2:1` at **+$23.66 per trade, t = 2.79**. Reported alone that is a
$23/trade strategy at a nominal p = 0.005. Against its own family it is noise. This is Harvey-Liu-Zhu (2016) in
one line, on this project's own data.

## 89.5 Engine validation — the identity holds on real bars

Not asserted, measured on the same 969 sessions:

- long + short with identical barriers, averaged: **+$2.00** — the 2021-2024
  equity drift, not zero, and correctly so
- random-sign gross over 4,000 draws: **+$2.11**; net of the $3.22 round turn,
  **-$1.11**. A coin returns exactly minus the fee.
- always-long net: **t = +0.56** over 969 sessions. The equity risk premium is
  real and *still* not monetisable through a bracket at this frequency.

## 89.6 The module: `oco_projected.py`

Three things it does that `oco.py` does not:

1. **Width from yesterday alone** — the requested hard overfit. Honest caveat
   printed every run: the 5-day mean is the *better* estimator (OOS R2 0.231,
   research/81-yesterday-tells-you-one-thing.md; Corsi 2009 HAR). Tonight yesterday's range was 223.8 pts against a
   5-day mean of 391.3 — a 43% underestimate. The overfit is shown its cost.
2. **Bars projected forward** across the session's remaining minutes, not drawn
   back over history. A bracket is a claim about the future; drawing it over
   the past makes it look already confirmed.
3. **A width ladder** with the account's own verdict on each rung.

It does *not* pick a direction, on the strength of 89.4.

## 89.7 What the ladder said about the actual account

Room **$36.04**. Narrowest rung (0.25x yesterday's range) needs a **$112**
stop. Every rung refused:

```
0.25  2.0    $112    $224   33%   stop $112 + cost $3.22 exceeds room $36.04
1.00  3.0    $448  $1,342   25%   stop $448 + cost $3.22 exceeds room $36.04
```

The standing request has been "set the OCO bounds VERY large and let it nearly
swing." The arithmetic answer: a wide bracket costs $112-$448 of room and the
account has $36. Not a judgement about the market — the account cannot buy the
instrument being asked for.

## 89.8 Bugs found and fixed

- Right-anchored level labels **clipped** ("TARG", "ENTR", "ACCO") whenever the
  projection band was narrow. Labels moved inside the band.
- Footer hit the **mathtext bug** — the same `$...$` italic defect fixed in
  `charts/build_guide.py` (research/78-the-visual-guide.md). The `esc()` rule was not inherited by the
  new module. It is now, at the source.
- `--floor` override kept the *registry's* provenance string, so a synthetic
  floor rendered as "$-2,000 (-$500 MLL, stated by the user)". Overrides now
  label themselves as overrides.

The first two are the same failure as research/78-the-visual-guide.md: a chart built and not read.
Both were caught by reading the rendered PNG, which remains the only method
that works.

Two more, in `oco_projected.py` logic rather than its chart:

- **`prior_session()` excluded today's completed session.** It filtered
  `d < today`, so a run at 22:00 CT — after the 15:00 close, when today's
  session is finished and is the correct calibration day for tomorrow — reached
  back to 09-04 instead of 09-08, four calendar days. Now includes today once
  the clock is past 15:00 CT. The tables in 89.7 were built on the stale day.
- **One interval table was serving four stop widths.** `interval_table` was
  built once at the 0.25x stop; the 0.50/0.75/1.00x rungs queried it anyway, so
  their `p_reach_this_session` came from the wrong stop's paths. Now one table
  per width.

## 89.9 What this can and cannot establish

Explore (<= 2024-12-31) is the only tranche left; VALIDATE and VAULT are spent
(research/26-audit-critical.md C1, research/27-tranche-correction.md), 2026 is sealed. Had a cell survived, it would have
been a **hypothesis**, confirmable only live-forward or on the one-shot
holdout. It did not survive, so nothing is owed.

Trials: 1,000. Project 13,868 -> 14,868. Bar 2.806 -> 2.815.
