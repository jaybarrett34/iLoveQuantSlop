# 64. Intraday periodicity — tested, and the published claim does not replicate

2026-09-08 ~05:10 CT. First item from the new literature brief.

## 64.1 The claim

Heston, Korajczyk & Sadka (arXiv:1005.3535, "Intraday Patterns in the
Cross-section of Stock Returns") report **return continuation at half-hour
intervals exact to the trading day, persisting at least 40 trading days** —
a stock's return in a given intraday interval predicts its return in the SAME
interval on subsequent days. Volume, order imbalance, volatility and spreads
show similar periodicity but do not explain the return pattern.

This is worth testing here for two reasons. It is genuinely falsifiable, and
it is **not in research/47-the-guru-sweep.md's four families** — that sweep tested time-of-day as a
LEVEL effect (does bucket k have a different mean?), never as autocorrelation
at a one-day lag (does bucket k on day t-1 predict bucket k on day t?).

Caveat carried up front: the published result is a **cross-sectional** effect
across many stocks. A single futures contract is a different object and a null
here is not a refutation of the paper.

## 64.2 The test

1,245 RTH sessions of 1-minute MNQ, split into 13 half-hour buckets. For each
lag, trade the sign of the same bucket's return `lag` days earlier. Scored per
SESSION on GROSS (research/46-the-cost-artifact.md), with the adjacent-bucket same-day control.

```
 lag  sessions  t_clustered  t_SESSION  gross $/sess  net $/sess
   1     1,244        -0.94      -0.97         -9.31      -51.17
   2     1,243        -0.18      -0.19         -1.80      -43.66
   3     1,242        -2.44      -2.47        -24.33      -66.19
   5     1,240        +0.44      +0.43         +4.35      -37.51
  10     1,235        -1.09      -1.16        -10.91      -52.77
```

**Lag 1 — the actual published claim — is t = -0.97. Nothing.** No
continuation at a one-day lag on this instrument.

## 64.3 The one cell that looks like something, and why it is not

Lag 3 gives t_session = **-2.47**, clearing the 1.89 ceiling for the 6 trials
in this family. Three reasons it is not a finding:

**It has no motivation.** The claim is about a one-day period. A three-day lag
is a maximum statistic over a sweep, and research/28-search-exhausted.md's whole point is that the
best of k trials looks good in pure noise.

**The project ceiling is not 1.89.** Against the ~13,601 trials already spent,
sqrt(2 ln 13607) = **4.36**. At -2.47 this does not come close.

**It cannot be collected even if real.** The sign is negative, so the tradeable
version is to FADE the lag-3 bucket, worth **+$24.33/session gross**. Thirteen
trades a session at $3.22 is **$41.86 of cost**. The effect is 58% of the fee.

Same shape as every other real-looking thing here: structure smaller than the
toll.

## 64.4 An incidental result worth recording

**Clustering inflation on this construction is 1.0x** — `t_clustered` and
`t_SESSION` agree to two decimals at every lag. That is unusual for this
project, where research/46-the-cost-artifact.md measured 2-3x inflation, and the reason is structural:
research/46-the-cost-artifact.md's trades OVERLAP in time, while half-hour buckets are disjoint by
construction. Non-overlapping partitions of a session are close to independent
even though they share a regime.

Worth knowing, because it means bucket-partition designs do not need the
per-session correction and window/overlap designs still do.

Trials added to the ledger: **6** (5 lags + 1 control).

## 64.5 The quarter-hour effect (arXiv:2607.09426) — mechanism real, return not

Claim: periodic algorithmic execution (TWAP/VWAP schedules firing on
:00/:15/:30/:45) leaves a footprint, and in crypto futures opening-activity
imbalance forecasts multi-hour returns. Tested on MNQ RTH 1-minute,
2021-2025, 32,996 observations per minute-of-quarter-hour bucket.

**The mechanism replicates.** Median volume at the boundary minute is
**1.22x** every other minute — periodic execution is visibly there, exactly as
the paper describes.

**The return is not collectable.**

```
 min%15     mean $        t
      0    +0.2553    +2.21   <-- the boundary
      8    +0.2226    +2.39
     11    -0.2259    -2.44   <-- largest |t|
```

Best |t| = 2.44 against a 2.33 ceiling for 15 trials, so it nominally clears
its own family — and against the project's ~13,613 trials the ceiling is
**4.36**, which nothing here approaches. More decisively, the largest mean
effect is **$0.2553 per contract against a $3.22 round turn: 7.9% of the fee.**

A confirmed microstructural footprint that moves price by an eighth of what it
costs to act on it. This is now the sixth independent instance of the same
result: the structure is real, the structure is smaller than the toll.

Trials added: **15**. Running ledger ~13,628.

## 64.6 OFI decay (arXiv:2508.06788) — and an independent validation of H5

The paper estimates a structural VAR on ES futures at **one-second** frequency
and reports that price/flow shocks "dissipate almost entirely within a
second". If that holds on MNQ it explains H5's failure directly: by a 30-60
second horizon there would be nothing left to trade.

Tested on our own 56,436 live 1-second depth snapshots (dead-feed rows
excluded per research/51-h5-decided.md §51.1).

**First attempt looked alarming and was my error.** The contemporaneous
correlation came out -0.003, which is impossible — Cont-Kukanov-Stoikov
establish that relationship as near-tautologically strong, so either the
alignment or the OFI feature was broken. It was the alignment: `ofi[i]`
accumulates DURING interval i and `mid[i]` is the mid at its END, so its own
move is `mid[i] - mid[i-1]`, not the forward difference I had used.

Corrected:

```
                                        corr per day                mean
own interval  mid[i]-mid[i-1]   +0.713 +0.679 +0.695 +0.740      +0.7067
next interval mid[i+1]-mid[i]   -0.002 -0.007 -0.001 -0.024      -0.0085
```

**Two things fall out, and the first matters more than the second.**

**The OFI implementation is validated.** Contemporaneous correlation +0.71,
R² ≈ 0.50, stable across all four recording days. That reproduces the
published contemporaneous result and had never been independently checked
here — the DomType mapping was verified against the docs (research/39-order-flow-and-the-reversal-thread.md) but the
resulting feature never was. **H5 therefore failed on the market, not on a
broken feature.** That alternative explanation is now closed, which is worth
more than the original verdict was.

**The predictive content is zero at one second** — -0.0085, and consistently
so across four independent days. The paper's claim replicates on a different
instrument: the information in order flow is entirely contemporaneous, and
there is nothing left even one second later, let alone at the 30-60s where H5
tried to trade it.

This is the strongest form a null can take here: the feature demonstrably
carries information (R² 0.50 same-interval), and demonstrably carries none
forward. Not a measurement failure — a property of the market.

Trials: 8 forward horizons + 2 alignment checks = **10**. Ledger ~13,638.

## 64.7 The attention-reversal analogue — a +$96/trade candidate, killed four ways

Barber, Huang, Odean & Schwarz (J. Finance 2022) find the top stocks bought
daily by Robinhood users earn **-4.7% abnormal over 20 days** — an attention
spike followed by reversal. Not directly testable (their proxy is Robinhood
holdings, discontinued 2020), but the mechanism has a daily-scale futures
analogue that research/47-the-guru-sweep.md never covered: it gated volume WITHIN sessions, never
day-over-day.

Rule: when a session's total volume exceeds 1.25x its trailing 20-day average,
FADE that day's move on the next session (RTH open to close, so no overnight
hold and Topstep-legal).

**First look: n=193, mean +$95.99/trade, t=+2.56.** Thirty times the $3.22
cost — by far the largest economic figure this project has produced, which is
precisely why it got the full battery rather than a note.

```
PER YEAR          2021 $+36.90 t+0.85    2024 $  +6.79 t+0.13
                  2022 $ -6.62 t-0.08    2025 $+313.91 t+2.75
                  2023 $+59.67 t+1.11
TRIM (research/18-mass-search-results.md)   full t+2.56  ->  drop 10 biggest winners  ->  t+0.75
SHUFFLE           observed +2.56 vs shuffled max +3.57 — DOES NOT BEAT IT
CEILING           family 2.04 (clears), project ~13,638 trials = 4.36 (does not)
VARIANCE          sd $522/trade against a $2,000 MLL cushion
```

**Dead four ways.** 2025 carries the entire result; ten trades out of 193 carry
80% of the mean; it loses to its own sign-shuffled control; and at $522 of
per-trade standard deviation it is unusable against a $2,000 cushion whatever
the mean.

### The process error, recorded

**I ran this on `data/mnq_history_full.json`, which spans 2021-2025 — so 2025
is in it, and 2025 is the VALIDATE and VAULT tranches, spent in research/26-audit-critical.md C1.**
The headline was carried by data this project is not allowed to search. The
explore-only years are +36.90 / -6.62 / +59.67 / +6.79, i.e. nothing.

`short_horizon.bars()` defaults to explore and requires
`allow_contaminated=True` to do otherwise — that guard is structural and it
worked everywhere it was used. This test bypassed it by reading the raw JSON
directly, which is exactly the hole the guard cannot close. The 1-minute work
in research/58-brackets-resolved.md and research/63-overnight.md has the same exposure and should be re-checked for
tranche leakage.

Trials added: **8**. Ledger ~13,646.

## 64.8 The tranche leak, quantified — and it changed nothing

`bracket_1m.py` had no tranche filter, so research/58-brackets-resolved.md, /59, /60, /61 and /63 all
ran on 2021-2025 including the spent validate and vault tranches. Filter
added, cache rebuilt: **998 explore sessions, against 1,245 before.**

Re-run explore-only:

```
BRACKET TABLE          with 2025    explore only
  $ 20/$ 40              96.8%          95.0%
  $ 20/$ 20             100.0%         100.0%
  $ 30/$ 60              48.4%          43.1%
  $ 40/$ 80              23.1%          18.2%
  $ 60/$120              10.3%           7.4%
  $ 80/$160               5.9%           6.1%
  $120/$240               4.5%           3.8%   <- still the optimum
  $160/$320               8.2%           7.4%

H4 DECISION            with 2025    explore only
  2.0 lots  flat/vol   19.0/17.7%     19.8/18.3%
  3.0 lots             21.8/21.4%     22.3/21.8%
  verdict                   FAIL           FAIL
```

**Every conclusion holds.** $120/$240 is still the optimum, the cliff below $40
is still a cliff, the ordering is unchanged, and H4 still fails by the same
margin. Numbers move 1-5pp, mostly slightly *better* on clean data.

So the leak was a genuine process breach with no material consequence — which
is the outcome to report honestly rather than quietly. It is also the second
distinct way this project has bypassed a structural guard: research/26-audit-critical.md C1 was a
missing filter inside the loader, and this was a module that never called the
loader at all. **A guard on the front door does not help when the analysis
climbs in a window.** `cs_build.py` reads the same raw file and should be
checked next.

The killed attention candidate in §64.7 is the one place the leak mattered:
its entire result was 2025.
