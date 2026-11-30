# 50. Working backwards — 9,504 trials, one power curve, and no direction

2026-09-06. research/47-the-guru-sweep.md swept 620 configurations of the retail canon *forwards*
— hypothesise a rule, test it — and passed zero. The obvious next question is
whether the search can be run the other way: find the forward moves that
**were** predictable, then characterise what preceded them.

This is a legitimate technique and it is the most dangerous thing this project
has attempted, because "find the winners, then describe them" is the textbook
shape of overfitting. Everything below is built around two requirements: the
trial count is stated, and every winner is re-scored on data it was not chosen
on.

Code: `working_backwards_lab.py`. Raw output: `results/working_backwards.json`.
Explore tranche only: 79,293 RTH 5-minute MNQ bars, 1,032 sessions,
2021-01-04 .. 2024-12-31. Cost $3.22/round turn (measured, research/32-exit-slippage-was-never-measured.md, research/35-protective-bracket.md).
Significance is t on **gross P&L per session** (research/46-the-cost-artifact.md).

## 50.0 The headline, which is about method

**A backward search over 9,504 trials cannot see a $5/trade edge that a single
forward hypothesis finds easily.** Planted into a real 13,369-row cell, a
+$5/trade signal reads t = +2.58 — comfortably past the 1.18 ceiling a
pre-registered hypothesis faces, and invisible against the 4.28 ceiling this
search bought. It takes **+$10/trade, roughly 3x the round-turn cost**, before
the backward search finds its own plant.

Working backwards is not more powerful than working forwards. It is *less*
powerful, by exactly the amount the trial count says, and the trial count is
enormous because a conditioning map is a cross-product.

## 50.1 The map — 4,752 cells, zero above the ceiling

Ten conditioning variables, all evaluable at signal time: trailing 6-bar range,
ATR(14), volume ratio, time of day, VWAP distance / ATR, prior-day range, day of
week, realised vol(12), signed bar body fraction, position in the day's range.
Each split into five bins (natural bins for weekday), then every 1D cell, every
half-hour clock cell, and **all 45 pairwise 2D cells**, at holds 3/6/12/24.

A cell is: *be long every bar the condition holds*; enter at the next bar's
open, exit at the close of bar entry+H, never across a session boundary. Its
mirror is the same number with the sign flipped, so **every cell is charged as
two trials**. The forward return is **demeaned per horizon before scoring**, so
no cell can win by containing index drift.

The scoring engine was re-implemented vectorised and **cross-checked against
`strategy_bench.stat_sessions()` on four real cells; maximum absolute
difference 8.9e-16.**

```
                     rows      cells proposed   cells scored (n>=30 sessions)
hold  3            69,936          1,188              1,163
hold  6            66,843          1,188              1,161
hold 12            60,657          1,188              1,161
hold 24            48,285          1,188              1,158
                                   -----              -----
                                   4,752              4,643

trials charged (two-sided)                     9,504
noise ceiling, family alone                     4.28
noise ceiling, +4,060 prior ledger              4.36
cells clearing 4.28                                0
largest |t| anywhere in the map                 3.68
```

The unconditional always-long baseline, for reference — this is what any cell
has to beat:

```
hold   mean $/bar    t      2021    2022    2023    2024
  3      +0.376    +0.64   +0.85   -0.52   +1.47   +0.15
  6      +0.802    +0.79   +1.05   -0.48   +1.57   +0.14
 12      +2.194    +1.17   +1.38   -0.43   +2.07   +0.15
 24      +3.891    +1.08   +1.42   -0.81   +2.22   +0.30
```

### The null agrees with the ceiling

A **session-level sign flip** — every forward return in a session flipped
together, so within-session dependence is preserved — 200 reps, recomputing all
4,643 cells each time:

```
null max|t| across the whole map    p50 3.59    p95 4.25    max 4.64
observed max|t|                              3.68
empirical p for the observed maximum         0.38
```

The empirical p95 of 4.25 and the analytic ceiling of 4.28 land on the same
number. Cells share rows heavily, which should have shrunk the effective trial
count below the nominal one; it did not measurably. **The largest result in the
entire conditioning map is at the 38th percentile of what randomness produces.**

### 1D map, max |t| per conditioning variable (20 cells each)

```
pos_in_range     2.94        vol_ratio        1.13
vwap_dist        2.65        body_frac        1.03
trail_range6     1.79        day_of_week      0.97
atr14            1.58        prior_day_rng    0.76
realised_vol12   1.54        time_of_day      0.59
```

The full 245-cell 1D grid is in the JSON under `map.full_1d_grid`. **Time of day
is the flattest variable in the map** — max |t| of 0.59 across its 20 quintile
cells, and **2.08 across the 45 scored half-hour cells** (the 14:00-14:30 bucket
at hold 6; nothing else exceeds 1.70). Consistent with research/44-volatility-microstructure.md's finding that
the intraday U is a reliable shape and a weak predictor: at the resolution
retail actually trades it, the clock carries almost nothing about direction.

## 50.2 What the top cells actually are: the research/44-volatility-microstructure.md tilt, rediscovered backwards

```
cell                                             hold   n rows   t_gross
trail_range6|q4 x realised_vol12|q2                 3    1,255    +3.68
prior_day_rng|q4 x realised_vol12|q2               12    2,048    +3.66
trail_range6|q1 x vwap_dist|q5                      3    5,120    +3.57
trail_range6|q1 x pos_in_range|q5                   3    4,171    +3.53
atr14|q1 x pos_in_range|q5                          3    4,706    +3.50
atr14|q1 x pos_in_range|q5                         12    4,020    +3.48
atr14|q1 x vwap_dist|q5                             3    5,898    +3.48
atr14|q1 x pos_in_range|q5                          6    4,495    +3.42
atr14|q1 x vwap_dist|q5                             6    5,628    +3.31
realised_vol12|q1 x pos_in_range|q5                 3    4,752    +3.28
```

Eight of the top ten are the same cell: **{lowest quintile of trailing range /
ATR / realised vol} x {top quintile of position-in-range or VWAP distance},
long.** Quiet market, price at the top of the day's range, it keeps going. The
two strongest 1D variables — position in range at 2.94, VWAP distance at 2.65 —
are that same statement with one leg removed.

This is research/44-volatility-microstructure.md §44.4's **small uniform continuation tilt**, found again by a
completely different route. That is the honest answer to "characterise what
preceded the predictable moves": a continuation tilt that the forward sweep
already found, that is still under the ceiling, and that research/47-the-guru-sweep.md measured at
+$2.49/trade gross against $3.22 of cost. Backwards and forwards converge on the
same object, and it is still too small to trade.

## 50.3 The spine: leave-one-year-out cell selection

Select the top 10 cells by |t| on three years, then score **those same cells,
sign-aligned to the selection direction, on the year they were not chosen on**.
The always-long t on the held-out year (demeaned target, averaged over holds) is
the comparator, because a year with residual positive drift lifts every
long-side cell for free.

```
held out   in-sample max|t|   held-out mean t   always-long that year   gain   same sign
  2021           3.80              +0.94              +0.60             +0.34    9/10
  2022           3.86              +0.86              -0.91             +1.77    7/10
  2023           3.20              +0.52              +1.26             -0.74    7/10
  2024           3.91              -0.12              -0.29             +0.17    5/10
  ------                           -----                                -----
  mean                             +0.55                                +0.38
```

**In-sample max |t| of 3.2-3.9 becomes a held-out mean of +0.55, of which +0.17
is the drift that year.** The selection gain averages +0.38 across four folds
and changes sign between them.

Pure 2024 holdout — select on 2021-2023 only, look at 2024 once:

```
best cell on 2021-23      time_of_day|q5 x vwap_dist|q5  h6    t_in +3.91
same cell on 2024                                              t_out -2.13
mean aligned t on 2024, top 10 cells                                 -0.12
```

The strongest cell in three years of data **reverses sign** in the fourth, at a
magnitude that would look interesting if you had found it first. Nothing here
survives.

## 50.4 Signed vs magnitude, on the same design matrix

The comparison that makes the number meaningful: fit **the exact research/44-volatility-microstructure.md M5
specification** — same features, same code path, same leave-one-year-out
blocking — and change only the target.

```
                                        OOS R2 (leave-one-year-out, whole-year blocks)
target, 30-min horizon (H=6)     2021     2022     2023     2024     mean
signed move, M5 spec           -0.0031  -0.0017  -0.0012  -0.0021  -0.0020
signed move, extended features -0.0042  -0.0020  -0.0014  -0.0035  -0.0028
signed move / ATR              -0.0053  -0.0002  +0.0008  -0.0023  -0.0017
|move|, log      (research/44-volatility-microstructure.md)    +0.1737  +0.1150  +0.0879  +0.1019  +0.1196
|move|, raw $    (research/44-volatility-microstructure.md)    +0.1797  +0.1346  +0.1117  +0.1384  +0.1411

target, 60-min horizon (H=12)
signed move, M5 spec           -0.0048  -0.0033  -0.0035  -0.0032  -0.0037
signed move, extended features -0.0067  -0.0039  -0.0020  -0.0039  -0.0041
|move|, log                    +0.1497  +0.0911  +0.0822  +0.0893  +0.1031
|move|, raw $                  +0.1745  +0.1094  +0.0938  +0.1150  +0.1232
```

**The magnitude figures reproduce research/44-volatility-microstructure.md to three decimals — 0.1196 against
0.120, 0.1411 against 0.141.** The pipeline is the same pipeline. On the same
rows, with the same features and the same validation, it explains **12% of the
variance of the size** of the next move and **less than zero of the variance of
its sign.**

The "extended features" spec adds every signed variable the map used —
mv3/mv6/mv12 over ATR, VWAP distance, signed body fraction, position in range,
session return so far, overnight gap over prior-day ATR, weekday dummies. Adding
all of them makes the signed R2 slightly *worse*, which is what adding
uninformative parameters does.

Shuffled-target control, signed, extended OLS, 20 reps: **-0.0009
[-0.0012, -0.0005]**. The real signed R2 of -0.0028 sits *below* its own
shuffled null. That is not "predictable in the wrong direction" — it is zero
with a mis-levelled intercept, the same mechanism that made research/44-volatility-microstructure.md's M0
baseline -0.059.

## 50.5 The gradient boosting result is not evidence, and the planted signal proves it

```
                          in-sample R2    OOS R2    per-year OOS
GBM, signed, H=6             +0.0929     -0.0287   -0.022 / -0.047 / -0.007 / -0.039
GBM, signed, H=12            +0.1292     -0.0321   -0.012 / -0.061 / -0.006 / -0.050

out-of-sample sign accuracy      H=6  0.5066    (always-long base rate 0.5276)
                                 H=12 0.5144    (always-long base rate 0.5357)
```

Depth-3, 200 iterations, learning rate 0.05, early stopping disabled (sklearn's
default early stopping splits randomly *within* sessions, which is the research/46-the-cost-artifact.md
clustering artifact reintroduced inside the model). In-sample R2 of 0.09-0.13 and
OOS of -0.03: **the gap is the overfit, and it is the whole of the fitted
signal.** The model's out-of-sample sign calls are *less* accurate than always
being long.

But the -0.03 does **not** support "no signal exists," because the same GBM
**fails to find a planted one**:

```
planted linear signal, true R2      OLS recovers     GBM recovers
0.005                                 +0.0069          -0.0182
0.002                                 +0.0016          -0.0223
```

**Only the OLS number carries the near-zero claim.** The GBM at this
signal-to-noise and sample size is an instrument that cannot see 0.5% of
variance; its negative reading is uninformative in both directions. Reporting
it as evidence of absence would have been wrong, and it is the kind of thing
this project has got wrong before.

## 50.6 The planted-signal check, and the power curve it produced

Plants go into the **target array only**, never into prices, or they would leak
into the features.

### (a) A per-trade edge in one real cell

+$X per trade added to every row of `vol_ratio|q3` at hold 6 (13,369 rows), then
the entire map is recomputed and the LOYO selection rerun:

```
$/trade   t_planted   rank of 1,161 cells at h6   in top-10 on 2021-23?   t on 2024   detected vs 4.28
    0       -0.45              743                       no                 -1.03          no
    5       +2.58               27                       no                 +0.53          no
   10       +5.62                4                      YES                 +2.10         YES
   15       +8.65                3                      YES                 +3.66         YES
   20      +11.65                1                      YES                 +5.22         YES
   30      +17.58                1                      YES                 +8.30         YES
   50      +28.90                1                      YES                +14.24         YES
```

The machinery works: at +$10/trade the planted cell is found, ranks 4th of 1,161,
is selected out-of-sample on 2021-2023, and confirms on 2024 at t = +2.10. The
gradient is monotone and clean.

**The detection threshold is between $5 and $10 per trade — between 1.5x and
3.1x the $3.22 round turn.** A $5/trade edge — economically the smallest thing worth
having, since it clears cost by 55% — moves from rank 743 to rank 27 and is
still invisible, because the ceiling this search bought is 4.28 and a single
pre-registered hypothesis faces 1.18.

That is the price of working backwards, stated in dollars.

### (b) A linear signal in the model

```
plant                                       OLS OOS R2 recovered
true R2 = 0.005, into the real target             +0.0069
true R2 = 0.005, into a SHUFFLED target           +0.0052     <- unbiased
true R2 = 0.002, into the real target             +0.0016
planted data, then target shuffled                -0.0006     <- collapses
```

Planted into a shuffled target — where the true R2 is exactly the plant and
nothing else — OLS recovers **0.0052 against a true 0.005**. The pipeline is
unbiased. The +0.0069 on real data is that recovery plus about 0.002 of
coefficient stabilisation, which is the expected direction.

**The machinery detects what is there and reports nothing when nothing is
there. Both directions verified.**

## 50.7 The best possible days — and it is a magnitude answer

Perfect-foresight P&L per session: five non-overlapping 12-bar trades, always on
the right side, minus $3.22 each.

```
4.9 trades/session   mean $483   median $429
best     2022-03-08   $2,142
worst    2023-11-23   $15
```

Predicting that from **open-time observables only** (log prior-day range, log
prior-day ATR, |overnight gap|/prior ATR, log first-15-minute range, weekday),
leave-one-year-out:

```
OOS R2   2021 +0.375   2022 +0.230   2023 +0.285   2024 +0.226   mean +0.279
```

```
perfect-foresight decile    PF $   prior-day range   |gap|/ATR   first-15m range
   1 (worst)                  131        206.2          2.74           54.2
   2                          214        216.8          3.16           67.0
   3                          284        211.7          3.61           79.4
   4                          343        228.6          4.24           83.0
   5                          405        262.5          3.53           79.9
   6                          464        266.9          3.58           88.6
   7                          534        293.6          3.67           93.7
   8                          624        290.1          3.67          106.9
   9                          757        316.6          3.66          101.5
  10 (best)                   984        370.5          3.72          130.1
```

Monotone in prior-day range and first-15-minute range; **not** monotone in the
gap. This is the research/44-volatility-microstructure.md magnitude model at session resolution, and it is
strong — 0.279 against 0.120 at bar resolution, because averaging over a session
removes most of the bar-level noise.

**Nine of the ten worst sessions are market holidays or half-days** — Labor
Day, MLK (twice), Presidents' Day, Memorial Day, Juneteenth, July 4th observed,
Thanksgiving (twice). Only one of the ten, 2023-12-19, is an ordinary session.
The single most reliable open-time predictor of an untradeable session is the
calendar, which needs no model at all.

None of this is a directional edge. It says which days are *big*, not which way.

## 50.8 The regime-filter question, answered separately and negatively

If certain days were structurally more directionally predictable, that filter
would be worth more than a signal. Split the sessions by each open-time
observable and refit the signed extended OLS **within each subset**,
leave-one-year-out:

```
split                bucket        n      signed OOS R2
prior_day_range        1        20,055        -0.0063
prior_day_range        2        20,244        -0.0119
prior_day_range        3        20,358        -0.0115
abs_gap                1        19,971        -0.0121
abs_gap                2        20,178        -0.0320
abs_gap                3        20,508        -0.0080
first15_range          1        19,572        -0.0339
first15_range          2        20,478        -0.0208
first15_range          3        20,607        -0.0101
day_of_week          Mon        11,487        -0.0282
day_of_week          Tue        12,471        -0.0214
day_of_week          Wed        12,351        -0.0249
day_of_week          Thu        12,300        -0.0085
day_of_week          Fri        12,048        -0.0256
```

**Fourteen subsets, all fourteen negative. Best -0.0063, worst -0.0339.** Every
subset is worse than the pooled fit, which is what happens when you split a
zero-signal problem into smaller zero-signal problems and spend degrees of
freedom on each.

No regime filter survives. There is no day type on which direction becomes
predictable.

## 50.9 The honest null, stated

If signed forward return is unpredictable, the analysis looks exactly like this:

1. The map's maximum |t| sits at the median of its own sign-flip null (3.68 vs
   p50 3.59, empirical p = 0.38) and under the analytic ceiling (4.28).
2. In-sample max |t| of 3.2-3.9 collapses to a held-out mean of +0.55, of which
   +0.17 is drift, with the selection gain changing sign across folds.
3. The strongest cell selected on three years reverses on the fourth.
4. Signed OOS R2 is -0.002 to -0.004, *below* its own shuffled null of -0.001.
5. A flexible learner reaches +0.13 in-sample and -0.03 out.
6. Every regime split makes it worse.
7. And the same pipeline, unchanged, returns +0.120 on the magnitude target and
   recovers a 0.005 plant at 0.0052.

Points 1-6 are what nothing looks like. Point 7 is why points 1-6 are a
measurement rather than a failure.

## 50.10 The count

```
conditioning cells proposed                                   4,752
   scored (n >= 30 sessions)                                  4,643
   charged, two-sided (long and short)                        9,504
leave-one-year-out selection folds                                4
pure 2024 holdout read                                            1
model specifications (2 horizons x 6)                            12
regime subsets fitted                                            14
session-level perfect-foresight fit                               1
planted-signal configurations                                     5
                                                             ------
trials this note                                              9,541
project ledger prior (research/28-search-exhausted.md 3,440 + research/47-the-guru-sweep.md 620)          4,060
project ledger after                                         13,601
noise ceiling, this family alone                               4.28
noise ceiling, ledger-inclusive                                4.36
cells clearing either                                             0
```

Not charged as directional trials, following research/44-volatility-microstructure.md: the magnitude and
perfect-foresight fits, which are R-squared results validated
leave-one-year-out rather than selections scored against a ceiling.

**This single note more than doubled the project's trial ledger.** That is the
structural cost of a conditioning map and the reason the ceiling is now 4.36.
It is also the argument against running another one.

## 50.11 What this establishes

1. **Direction is not conditionally predictable on this instrument at this
   timeframe.** Not in any of 4,643 cells of a ten-variable conditioning space,
   not in any pairwise interaction, not at 15, 30, 60 or 120 minutes.
2. **Backwards is weaker than forwards, quantifiably.** The ceiling scales with
   the cross-product; the detectable effect size scales with the ceiling. A
   backward map over 9,504 trials needs between 1.5x and 3x the round-turn cost
   per trade before it can see its own plant. Forward testing one pre-registered rule needs about
   a third of that.
3. **Backwards and forwards found the same object.** The strongest cells are
   quiet-market continuation from the top of the day's range — research/44-volatility-microstructure.md §44.4's
   tilt, arrived at from the opposite direction. Convergence on a sub-ceiling,
   sub-cost effect is the most that either method produced.
4. **Magnitude remains the only thing this project can predict.** 0.120 at bar
   resolution, 0.279 at session resolution, against -0.003 for direction on the
   identical design matrix.
5. **A flexible model's negative OOS R2 is not evidence of absence** unless it
   is shown to detect a plant. This one did not.

## 50.12 Nothing deployed

No cell was promoted. No hypothesis was pre-registered — nothing cleared the
held-out table in §50.3, which is the gate this note set for itself before
running. H6 (FVG continuation) and H7 (ATR momentum) are unchanged and still
unfunded. Nothing in the live path changed.

The magnitude result is a reproduction of research/44-volatility-microstructure.md, not a new finding, and it
still feeds sizing rather than entry, and it still has to be scored against the
research/24-consistency-inverts-sizing.md consistency rule before it is wired to anything.
