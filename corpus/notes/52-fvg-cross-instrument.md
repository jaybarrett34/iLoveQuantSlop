# 52. FVG continuation does not replicate across instruments

2026-09-07. Databento 1-minute history for MNQ / MES / MYM / M2K was purchased
yesterday, which makes the test research/40-fair-value-gaps.md could not run: the same rule, the same
window, four correlated instruments. This is the test that killed the volume
rule (research/36-volume-decomposed-and-the-news-filter.md §36.1). It is a strictly stronger test than waiting ~83 sessions
for more MNQ data.

Code `fvg_cross_instrument.py`. Data `results/fvg_cross_instrument.json`.

## 52.1 The aggregation check PASSED, decisively

Everything downstream depends on the new 1-minute files aggregating to the same
5-minute bars the project already uses. `cs_build.py verify`, extended to a
per-bar O/H/L/C comparison against `short_horizon.bars()`:

```
overlapping bars              98,988   (2021-01-04 .. 2025-12-31, 1,289 sessions)
only in old series                 0
only in new pipeline               0
sessions with identical bar count  1,289 / 1,289
bars where the four o/h/l/c ratios disagree by >1e-12   0  (0.0000%)
max within-bar spread of the ratio                      1.55e-15
close-to-close return difference: median 1.1e-16, max 1.3e-15
```

Timestamps, bar counts and session structure are **identical**. OHLC agrees
**exactly up to one scale factor per contract era** — 21 eras, one per the 20
rolls, the last equal to 1.000000:

```
2021-01-04  old/new = 1.170628      2023-06-12  1.125193
2022-03-14           1.172936       2024-06-17  1.067453
2022-12-12           1.151140       2025-06-16  1.019604
2023-03-13           1.139010       2025-12-16  1.000000
```

So the old `mnq_5m_continuous.json` is a **ratio back-adjusted** series anchored
on the last contract; the new file is the **raw front-month splice**. All four
instruments produce 98,988 bars over the same 1,289 sessions with no missing
5-minute slots, so the "identical window" research/36-volume-decomposed-and-the-news-filter.md insisted on is literal.

**Two consequences travel with every comparison to research/40-fair-value-gaps.md**, and §52.6
quantifies both. (i) `gap >= 5 points` on the ratio-adjusted series was
`5 / 1.171 = 4.27` raw points in 2021 — a *looser* threshold early, converging
to equal by late 2025, never tighter. (ii) More importantly, the same ratio
inflates every dollar of P&L booked on that series. The $10/contract threshold
used here is constant in dollars and the P&L is actual traded prices, so §52
will not match §40.8's figure directly. §52.6 shows the exact transformation
that does reproduce it, and splits the difference into those two causes.

The 20 roll gaps are large (up to **+297 points**, unadjusted) but **every one
falls at 00:00 UTC**, outside RTH, and the scan runs per-session — so no roll
discontinuity can manufacture an intra-session FVG.

## 52.2 What was run, and the criterion written before running it

Rule unchanged from research/40-fair-value-gaps.md: bullish FVG is bar *i*-2's high below bar *i*'s
low; trade the CONTINUATION direction; enter at the next bar's open; exit at the
close *hold* bars later; never cross a session boundary.

Threshold **in dollars per contract**, not points (`fvg_shadow.py`): $10 is 5
pts on MNQ, 2 on MES, 20 on MYM, 2 on M2K. A raw-point threshold is not a
comparable signal — 5 pts is 20 ticks on MNQ and 5 on MYM.

**The entry window is capped at signal bar <= 16 for every hold** (research/48-long-horizon.md
§48.7). Uncapped, only the first ~17 bars of a 78-bar session can fit a 60-bar
hold, so "longer hold" silently becomes "morning entry". Capped, the trade set
is identical across h12 and h24; h60 additionally loses the 44 half-day
sessions that are too short to fit the hold (MNQ 2,860 -> 2,814 trades, 1.6%).
So the ladder measures hold length alone, to within that 1.6%. This is
the sharpest available form of the H6 claim, and it is the primary table. The
uncapped grid is in the JSON for comparability with §40.3/§40.8 only.

Pre-specified in the script docstring before the run — per instrument, at
gap >= $10, capped:

```
(a) net $/trade > 0 at ALL of holds 12, 24, 60
(b) net $/trade strictly increasing across 12 -> 24 -> 60
(c) t_gross > 0 at hold 60
```

Significance is gross P&L, one observation per session (research/46-the-cost-artifact.md). Costs enter
the *decision*, never the *test*.

## 52.3 The four-instrument gradient — H6 does NOT replicate

gap >= $10/contract, entry bar <= 16, at the measured MNQ cost of $3.22 and the
same 4-tick assumption on the others ($6.22 on MES, whose tick is $1.25):

```
        ---------------- net $/trade ----------------      ------- t_gross -------
sym     trades   h=12     h=24     h=60                    h=12   h=24   h=60    IC(h60)
MNQ      2,814   +1.71    +2.05    +9.14   PASS            +1.33  +1.07  +1.77   +0.041
MES      1,882   -1.98    -4.30    -1.70   FAIL  net<=0    +1.78  +0.61  +0.91   +0.024
MYM      1,534   -2.34    -1.97    +0.40   FAIL  net<=0    +0.47  +0.49  +0.89   +0.027
M2K      1,589   -2.36    -3.25    -2.88   FAIL  net<=0    +0.52  -0.02  +0.11   +0.003
```

**One of four passes, and it is the instrument the hypothesis was fitted on.**

Monotone increasing net across the three holds: MNQ yes, MYM yes (but from
negative), MES no, M2K no. **2 of 4.**

And MNQ's pass is thinner than the word suggests. Gross $/trade goes +4.93 ->
+5.27 -> +12.36: the 12 -> 24 step is +$0.34, essentially flat, and t_gross
*falls* from +1.33 to +1.07 before rising to +1.77. The whole gradient is one
jump, at hold 60, on one instrument.

Not one t_gross in the table clears any ceiling — 2.23 for the 12 focal cells
alone, 3.09 for the 120 cells actually swept here, 4.04 counting the ~3,440
already spent (research/28-search-exhausted.md). The largest is MNQ's +1.77.

### The permutation control finishes it

Sides permuted across the trade population, preserving every trade's timing,
magnitude and the long fraction (sign-shuffling is the wrong control for a rule
that is not 50/50 long). 500 reps, per-session gross t recomputed:

```
        observed t_gross      null p95        verdict
MNQ h60      +1.77             +1.64          above p95, barely
MES h12      +1.78             +1.51          above p95
the other 10 focal cells                      INSIDE the null
```

Two of twelve cells reach a nominal 5% level in a family of twelve, and one of
those two (MES h12) is net-negative and of no interest. That is what a null
looks like.

### Pooled over the three genuinely unseen instruments

MES/MYM/M2K have never been searched for this rule. Standardising each
instrument's per-session gross by its own sd and averaging across the three:

```
hold 12   1,159 sessions   mean z +0.033   t = +1.44
hold 24   1,159 sessions   mean z +0.018   t = +0.78
hold 60   1,142 sessions   mean z +0.028   t = +1.14
```

Nothing, and not monotone.

### The gap-size gradient fails on all three unseen instruments

§40.3's claim was monotone in **both** dimensions. The second dimension fails
harder than the first. Gross $/trade at hold 60, capped, by gap threshold:

```
sym      gap $0    gap $10   gap $20     direction
MNQ      +11.48    +12.36    +13.73      increasing   (as claimed)
MES       +5.67     +4.52     -1.31      DECREASING
MYM       +2.85     +3.62     -0.54      turns down
M2K       +1.90     +0.34     -3.03      DECREASING
```

"Bigger gap is better" holds on MNQ and on nothing else — reversed outright on
MES and M2K, and non-monotone on MYM, which rises then falls. This is the
signature research/36-volume-decomposed-and-the-news-filter.md §36.2 used to convict the volume rule — a real continuation
mechanism should strengthen with signal strength, not weaken above a threshold.
Here it strengthens on the discovery instrument and weakens on the other three.

## 52.4 This is milder than the volume rule's failure — and it does not matter

research/36-volume-decomposed-and-the-news-filter.md's volume rule was **negative** on all three non-MNQ instruments. Here
GROSS $/trade at hold 60 is positive on all four:

```
MNQ +12.36    MES +4.52    MYM +3.62    M2K +0.34
```

So the sign does not flip. But the magnitudes on the other three are
economically trivial and statistically indistinguishable from the permutation
null, and MNQ's is 3-36x larger than any of them. A microstructure effect that
is 3x stronger on the Nasdaq micro than on the S&P micro — instruments whose
underlyings move together — is not a microstructure effect. It is a fit.

## 52.5 The §40.3 grid replicates in SHAPE on MNQ

Step 1 of the assignment: the published grid, re-run uncapped on the new data.
Net $/trade, gap threshold in the units each run used:

```
research/40-fair-value-gaps.md §40.3   (old series, 2021-2024)   |   new data (2021-2025), $ threshold
            h3     h6     h12    h24       |            h3     h6     h12    h24
gap  0    -1.50  -1.52   +0.93  +2.10      |  gap $0  -1.64  -1.52   +0.83  +2.73
gap  5    -1.24  -1.08   +1.16  +4.36      |  gap $10 -0.98  -0.46   +1.84  +5.29
gap 10    -1.50  -1.97   +0.91  +5.16      |  gap $20 -1.06  -0.93   +2.52  +9.09
```

Every sign matches; the hold gradient runs the same way in every row; the gap
gradient at h24 runs the same way. **The pipeline agrees with the published
numbers.** On MNQ, in-sample, the §40.3 shape is real and reproducible.

## 52.6 MNQ itself has weakened — and part of the old number was an artifact

The published §40.8 cell, decomposed (`fvg_cross_instrument.py decompose`):

```
MNQ, explore tranche (1,032 sessions), hold 60, entry bar <= 16
                                                   trades  gross/tr  net/tr   t
A  old series, gap >= 5 old points  (§40.8 cell)    2,337   +20.77  +17.55  +2.49
B  new series, threshold AND P&L rescaled by ratio  2,337   +20.77  +17.55  +2.49
C  new series, threshold rescaled, P&L not          2,337   +18.14  +14.92  +2.48
D  new series, gap >= 5 raw pts = $10 (§52)         2,253   +16.04  +12.82  +2.16
```

**B reproduces A exactly** — same trade count, same dollar, same t to two
decimals. That is the end-to-end pipeline check on the FVG rule itself, not just
on bars, and it passes.

The A -> D drop splits cleanly:

```
A -> C   -$2.63/trade   the old series INFLATES P&L
C -> D   -$2.10/trade   the dollar-constant threshold selects fewer, later gaps
```

### ❌ A project-wide correction falls out of this

`data/mnq_5m_continuous.json` is ratio back-adjusted, so a 10-point 2022 move
prints as 11.5 points and books **$23.00 instead of $20.00**. The mean era ratio
over the explore tranche is **1.135**. So **every dollar figure computed through
`short_horizon.bars()` on the explore tranche is overstated by ~13.5% on
average, and ~17% in 2022** — the year that carries most of the surviving
results. That loader feeds most of the project's labs; research/46-the-cost-artifact.md §46.7 lists
them. Anything reading a different file has not been checked.

t-statistics are almost untouched (2.49 -> 2.48): the scaling is constant within
a contract era, so it cancels in a ratio of mean to standard deviation. This is
the same class of error as research/46-the-cost-artifact.md and as the six of seven criticals in
research/26-audit-critical.md — a number computed correctly in one context carried into another where
it does not apply. It moves economics, not significance. Nothing needs
re-testing; dollar figures quoted from explore should be read ~13% high.

### And 2025 went the wrong way

```
MNQ gap $10, capped     trades   gross/tr    net/tr   t_gross
2021-2024                2,253    +16.04    +12.82     +2.16
2025 only                  561     -2.44     -5.66     -0.13
2021-2025                2,814    +12.36     +9.14     +1.77
```

Gross is negative in 2025 at hold 24 (-$5.28) and hold 60 (-$2.44), and positive
but far under cost at hold 12 (+$2.54 gross, -$0.68 net). Reading the *net* sign
as a market fact at h12 would be exactly the research/46-the-cost-artifact.md error, so: h12 is
uninformative, h24 and h60 are negative.

2025 is not a clean holdout — the tranche was spent by other MNQ work (research/26-audit-critical.md
C1). But it was never searched for *this* rule, and it is the closest thing to a
fresh read that exists on MNQ today. **The headline t_gross = 2.49 that H6 was
built on is 2.16 once the P&L artifact and the threshold are fixed, and 1.77
once 2025 is included.**

## 52.7 2022 is NOT special — and this is the strongest evidence of all

research/40-fair-value-gaps.md §40.8 flagged that 2022 carried MNQ (IC 0.099 vs 0.030 in 2021). It
does — and nowhere else. Per-year IC at gap $10, hold 60, capped:

```
sym      2021      2022      2023      2024      2025    best year
MNQ    +0.0097   +0.1006   +0.0509   +0.0418   -0.0081    2022
MES    -0.0184   +0.0532   +0.0328   -0.0415   +0.0651    2025
MYM    -0.0060   -0.0333   +0.0314   +0.0116   +0.1203    2025
M2K    -0.0420   +0.0094   -0.0044   +0.0576   +0.0058    2024
```

Four instruments, four different best years. **MYM's 2022 is its worst year.**
13 of 20 instrument-years are positive, where a coin flip gives 10 (P = 0.13).

Correlation of the five-year IC vectors, pairwise:

```
MNQ-MES  +0.13    MNQ-MYM  -0.73    MNQ-M2K  +0.28
MES-MYM  +0.41    MES-M2K  -0.21    MYM-M2K  +0.06
                         mean pairwise:  -0.009
```

**Zero.** These four track underlyings correlated ~0.85-0.95 in daily returns.
If FVG continuation were a real effect that strengthened in a displacement-heavy
regime, its year-to-year strength would co-move across them. It has no
relationship at all. Each instrument's "good years" are its own noise.

## 52.8 Costs — and why the verdict does not depend on them

$3.22 is measured on MNQ only (research/32-exit-slippage-was-never-measured.md). For the others, fees of $1.22 are the
same published micro-equity-index schedule (MYM's is *inferred* from the family,
not separately verified) and the 4-tick slippage is an unverified assumption.
M2K and MYM are an order of magnitude thinner than MNQ and MES:

```
mean volume per RTH 5-minute bar:  MNQ 11,837   MES 10,527   MYM 1,092   M2K 937
```

so their real slippage is likely *worse* than 4 ticks, not better. Net $/trade at
gap $10, capped, across the range:

```
        slip=0tk ($1.22 RT)      slip=4tk (baseline)      slip=8tk
        h12   h24   h60          h12   h24   h60          h12   h24   h60
MNQ   +3.71 +4.05 +11.14       +1.71 +2.05  +9.14       -0.29 +0.05  +7.14
MES   +3.02 +0.70  +3.30       -1.98 -4.30  -1.70       -6.98 -9.30  -6.70
MYM   -0.34 +0.03  +2.40       -2.34 -1.97  +0.40       -4.34 -3.97  -1.60
M2K   -0.36 -1.25  -0.88       -2.36 -3.25  -2.88       -4.36 -5.25  -4.88
```

**t_gross is untouched by any of this** — cost is a constant subtracted from
every observation. So the cost assumption can only move the *economics* column,
never the *significance* column, and the significance column already says no.

What survives which assumption:

- **At zero slippage — free trading, fees only** — MES and MYM turn net-positive
  at h60 and M2K stays negative. Monotonicity still fails on MES and M2K. The
  replication fails **even if execution were free**, which is the point: no
  slippage assumption can rescue it.
- **At the measured MNQ cost**, only MNQ is net positive at every focal hold.
- **At 8 ticks**, plausible for M2K and MYM given their volume, three of four
  are negative at every hold and MNQ h12 goes negative too.

## 52.9 ❌ Verdict — H6 is not supported, and I think it is fitted

> **H6 (amended, research/40-fair-value-gaps.md §40.8): "The FVG continuation effect is REAL and its
> net edge increases monotonically with hold length."**
>
> **Not supported.** On the identical 1,289-session window, the gradient
> replicates on 1 of 4 instruments (2 of 4 for monotonicity alone), the
> companion gap-size gradient fails on all three unseen instruments (reversed
> on MES and M2K, non-monotone on MYM), no
> cell clears any noise ceiling, ten of twelve focal cells sit inside a
> permutation null, the pooled statistic over the three unseen instruments is
> t = +1.14, and the per-instrument year-by-year strength is *uncorrelated*
> across four instruments that move together.

My honest read: **fitted, at maybe 15-20% that it is real.** Before today I would
have said 30%. Four things moved me:

1. The **zero** correlation of year-IC across four correlated instruments
   (§52.7). This is the cleanest signature in the whole result. A real effect
   has a shared time profile; noise does not.
2. MNQ's own number **fell** (2.49 -> 1.77) the moment a year it had not seen
   was added and the threshold was made dollar-honest (§52.6).
3. The **gap-size gradient fails** on all three unseen instruments (§52.3).
   §40.3 leaned on monotonicity in two dimensions as the thing distinguishing
   this from the fitted volume rule. Only one dimension was ever tested off
   MNQ, and the other one fails.
4. The three unseen instruments are **flat, not negative**. That is weaker
   evidence than research/36-volume-decomposed-and-the-news-filter.md's outright sign flip — but "positive and indetectable
   on three instruments, large on the one it was found on" is exactly the shape
   of a maximum statistic.

The residual 15-20% is because the gross sign is positive on all four at h60 and
the direction of the gradient is right on two. That is not nothing. It is just
not enough to spend anything on.

### What this does NOT establish

That FVG structure is meaningless. The retracement version's collapse (§40.7)
and this are both null results, and the honest summary of the whole FVG line is
now: **no version of it, in either direction, has produced a signal
distinguishable from noise on this project's data.**

### Consequences

- **H6 is not withdrawn, but it is downgraded.** It was registered against
  post-2026-09-06 data and that clock still runs; `fvg_shadow.py` keeps
  logging. But nothing should be built on it, and if the live sample eventually
  clears t=3.0 on MNQ alone while the other three stay flat, that should be read
  as the same fit persisting, not as confirmation.
- **The pre-registered decision rule should be amended to require the
  cross-instrument condition.** MNQ-alone was always a weak bar; this run shows
  why. `fvg_shadow.py` already logs all four, so the data will be there.
- **Nothing is deployed. Nothing changes in the live path.**

### Trial accounting

120 cells swept here (3 gaps x 5 holds x 4 instruments x {capped, uncapped}),
plus 12 permutation controls and 5 summary statistics (S1-S5). Ceilings: 2.23 for the 12
focal cells, 3.09 for this sweep, 4.04 including the ~3,440 already spent
(research/28-search-exhausted.md).

The focal maximum is **+1.77** (MNQ h60). The maximum anywhere in the 120 is
**+3.56**, and it must be reported rather than buried: MYM, gap **$0** (no
threshold), uncapped, hold 3 — 20,000 trades, 15.5 per session, and net
**-$2.33/trade**. It clears this sweep's 3.09 ceiling and not the 4.04 one, it
is the most overlap-heavy corner of the grid, it has the wrong sign on the gap
gradient the hypothesis is about, and it loses money. It is a maximum statistic
doing what maximum statistics do, and no claim rests on it.
