# 44. Volatility and microstructure — the direction is empty, the size is not

2026-09-06. The family with the strongest prior of being non-empty: research/36-volume-decomposed-and-the-news-filter.md
established that volume predicts MAGNITUDE monotonically ($86 → $186 median
60-minute move across volume buckets) while failing to predict DIRECTION. The
task was to look for direction anyway, and to nail the magnitude relationship
down properly.

Both halves are reported, and they are kept apart on purpose. **Directional
results have to beat a noise ceiling. Magnitude results are about R-squared
and are far more likely to be real.** Conflating them is how this project
produced four objective-function reversals.

## 44.1 What was tested

1,032 sessions, 79,293 RTH 5-minute bars, explore tranche only
(2021-01-04 .. 2024-12-31). Costs are the measured $3.22 round turn
(research/32-exit-slippage-was-never-measured.md, research/35-protective-bracket.md). Code: `volatility_micro_lab.py`. Raw output:
`results/volatility_micro.json`.

| # | family | rules |
|---|---|---|
| 1 | volatility breakout | squeeze (6/12-bar range < 0.5x or 0.7x its own trailing average) then break out; squeeze then pre-trend; NR7; inside bar |
| 2 | ATR-normalised momentum | net move over 3/6/12 bars > 1 or 2 x ATR(14) |
| 3 | range expansion | bar range > 1.5/2.0/3.0x trailing-20 average; 6-bar range > 1.5x its average |
| 4 | gap-in-volatility | realised vol over last N / prior N >= 1.5 or 2.0 |
| 5 | volume-weighted | the strongest cell of each family above, gated on volume ratio > 1.5 and < 1.0 |

52 named rules were run at holds 3, 6, 12, 24 = 208 configurations; 207
were scored (`inside-bar cont | vol>1.5` at hold 24 fell under the n>=30
floor). Every rule was run both as CONTINUATION and as FADE. Entry at the
next bar's open, exit at the close of bar `entry+hold`, never across a
session boundary.

### The scoring basis, corrected mid-run

Significance is **t on GROSS P&L with one observation per SESSION**
(`strategy_bench.run_sessions`), not per trade and not on net. Two errors
this avoids, both of which had already bitten research/40-fair-value-gaps.md (see its §40.7):

1. **Clustering.** Trades inside one session overlap in time and share a
   regime. Treating each as an independent draw inflates t by 2-3x. These
   rules fire on up to half of all bars, so the inflation here is severe.
2. **Gross vs net.** With many signals per session at a fixed $3.22 each,
   a t-test on net P&L detects the commission with enormous confidence and
   says nothing about predictability.

Net P&L is still reported, beside the t, for economics only. The scoring
in `volatility_micro_lab.scan()` computes gross-per-session in one pass so
it can also collect per-year and per-trade figures; it was **cross-checked
against `strategy_bench.stat_sessions()` on four cells and matches to 1e-9**
(+2.4696, +2.2366, +2.5726, +2.4737).

One structural consequence: on this basis a FADE cell is the exact sign
mirror of its CONT cell — same trades, `t_gross` flips sign, nothing else
changes. Both are still counted as trials, which makes the count a
conservative two-sided one.

## 44.2 DIRECTIONAL — 207 trials, zero pass

```
trials this family                 207
noise ceiling, family alone       3.27
noise ceiling, +3,440 prior       4.05     (research/28-search-exhausted.md ledger)
cells clearing 3.27                  0
```

The whole top of the table:

```
rule                              h  trades   gross/sess  tGROSS  net/trade  yrs+
rv6 x1.5 regime cont | vol<1.0   12   6,932      +37.98   +2.57     +2.37    3/4
mv3/ATR14>2.0 cont                3   2,891      +16.62   +2.47     +1.89    3/4
mv12/ATR14>2.0 cont              12  18,034     +105.02   +2.47     +2.78    4/4
mv12/ATR14>1.0 cont              12  33,210     +139.86   +2.45     +1.13    4/4
rv6 x1.5 regime cont             12  10,324      +58.30   +2.45     +2.58    4/4
mv12/ATR14>2.0 cont               3  21,221      +43.87   +2.40     -1.09    4/4
barrange>1.5x avg20 cont         24   2,227      +27.11   +2.39     +7.43    3/4
barrange>2.0x avg20 cont         24     552      +30.84   +2.24    +17.51    4/4
```

Best in the family is **t = +2.57 against a ceiling of 3.27**, and that cell
is a volume-gated variant — i.e. the one that had two extra degrees of
freedom spent on it.

A session-level sign control (same trades, random signs, resummed per
session, 500 reps) puts the null where you would expect:

```
cell                            |tG|   null |t| p95   null |t| max
rv6 x1.5 regime cont | vol<1.0  2.57       1.90          3.12
mv12/ATR14>2.0 cont  h=12       2.47       1.93          3.14
mv12/ATR14>1.0 cont  h=12       2.45       2.08          3.47
barrange>1.5x avg20 cont h=24   2.39       2.08          3.42
```

Every observed |t| sits **above** its null's 95th percentile and **below**
its null's maximum. Read alone each is nominally p < 0.05. But with 207
trials roughly 10 cells are expected to clear a nominal 5% threshold by
chance, and 13 cells reaching it — from a handful of distinct signals that
share most of their trades — is no more than that. **The ceiling is the
arbiter here, not the sign control**, and the ceiling is 3.27. Nothing is
established.

## 44.3 On the OLD basis this family would have reported 60 "passes"

```
cells clearing 3.27 on gross P&L per session:     0
cells clearing 3.27 on net P&L per trade:        60
```

All 60 were on the FADE side, and every one of them is the arithmetic
mirror of a CONT cell with a small positive gross tilt. The largest was
`mv12/ATR14>1.0 fade` at hold 3, **t = -13.23** on the old basis — which,
computed correctly, is `t_gross = -2.33`. That number would have been the
headline of this note. It is the commission and the clustering, in that
order, and nothing else.

This is the second note in two days to have this happen (research/40-fair-value-gaps.md §40.7).
It should be treated as the default failure mode of the bench, not as a
one-off.

## 44.4 What the family actually says: a small, uniform continuation tilt

Across families 2-4, **51 of 56 continuation cells are positive gross** —
all 24 ATR-momentum cells, 12 of 16 range-expansion cells, 15 of 16
vol-regime cells — and their fade mirrors are negative by construction.
The gradient is in the right direction — bigger ATR move, wider bar,
longer hold all raise the gross tilt — which is the monotonicity property
research/40-fair-value-gaps.md §40.3 argued is what a real mechanism looks like.

```
pooled gross across the 88 continuation cells   +$2.49 / trade
measured round-turn cost                        -$3.22 / trade
                                                ------
pooled net                                      -$0.73 / trade
```

**The average gross tilt in this entire family is $2.49 and the cost is
$3.22.** That is the honest summary. There is a directional tilt; it is
smaller than the friction. Nothing that follows from a signal this size can
be traded on a 1-lot at these costs, and inverting it is worse still —
inverting pays the round turn twice (research/40-fair-value-gaps.md §40.7).

The one corner where the gross tilt exceeds cost by a real margin is the
rare, wide-bar end: `barrange>2.0x avg20 cont` at hold 24 nets +$17.51/trade
and is positive in 4 of 4 years — but it is 552 trades over four years
(0.5/session), and its t_gross of 2.24 is far under the ceiling.
Recorded, not believed.

## 44.5 The flattest null in the sweep: squeeze / NR7 / inside-bar

The compression-breakout idea — "squeeze", NR7, inside-bar breakout, all
the same claim — has **no gross tilt at all**, in either direction:

```
rule                            best h   trades   gross/sess  tGROSS  net/trade
squeeze6<0.7x breakout cont         12    3,896       +2.15   +0.26     -2.66
squeeze12<0.7x breakout cont        12    1,939       +5.30   +0.80     -0.83
NR7 cont                             6   11,023      +10.78   +1.19     -2.21
inside-bar cont                     24    6,147      +24.46   +1.67     +0.87
squeeze6<0.5x breakout cont         24      653       -6.81   -0.80     -8.21
```

Maximum |t_gross| across all 64 cells in family 1 is **1.67**
(`inside-bar cont`, hold 24), against a ceiling of 3.27. Family 1 is the
flattest of the five. Traded net it loses about the cost per trade, which is
exactly what a zero-signal rule does.

This is a **null**, not a negative, and the distinction is the whole lesson
of research/40-fair-value-gaps.md §40.7. The finding is *no gross tilt* — not *a big net loss*.
A big net loss would only have been the commission. So the correct claim
about the most widely taught volatility setup in retail is not "it loses";
it is "it contains no directional information, and therefore loses the
spread". That is a weaker sentence and a better-supported one.

## 44.6 Volume gates change nothing

Family 5 gated the strongest cell of each family on volume ratio:

```
base cell                         ungated tG    | vol>1.5    | vol<1.0
rv6 x1.5 regime cont  h=12           +2.45         +1.91        +2.57
mv3/ATR14>2.0 cont    h= 3           +2.47         +2.04        +1.00
barrange>1.5x cont    h=24           +2.39         +1.76        +0.64
inside-bar cont       h=24           +1.67         +1.86        +1.62
```

No consistent direction, and the `vol>1.5` gate cuts trade counts by
80-95% (`inside-bar cont | vol>1.5` has 100 trades in four years). The
best gated number, +2.57, is a 0.12 improvement on ungated bought with two
extra parameters. That is not an effect.

**Volume does not improve any directional rule in this family.** Consistent
with research/36-volume-decomposed-and-the-news-filter.md §36.2 and with research/38-studying-the-losses.md §38.2.

## 44.7 MAGNITUDE — this is the half that works

Target: `|close(entry+H) - open(entry)| x $2/pt`, at every eligible bar
(not only signal bars), for H = 6 bars (30 min) and H = 12 bars (60 min).
Features are all strictly at-or-before the signal bar. Fit is OLS on
`log(|move| + 1)`; raw-dollar fits are reported too.

Generalisation is **leave-one-YEAR-out** — fit three years, predict the
fourth. The held-out block is a whole year, so neither within-session
clustering nor the 12x overlap of 60-minute targets can flatter it. No
p-values are quoted on coefficients, for the same reason.

Time-of-day is entered FIRST and deliberately, because the intraday
volatility U is already established elsewhere (mean bar range 28.51 bp at
09:30-09:55, 13.23 bp at 13:30-13:55, 17.28 bp at 15:30-15:55). The
interesting question is what the other features add beyond it.

### The nested ladder, 30-minute horizon (n = 66,843)

```
model                    OOS R2 by year (leave-one-year-out)          mean    dR2
M0  intercept            2021 -0.058  2022 -0.154  2023 -0.025  2024 -0.000  -0.059
M1  +time-of-day         2021 -0.040  2022 -0.142  2023 -0.009  2024 +0.018  -0.043  +0.016
M2  +prior-day/session   2021 +0.103  2022 +0.048  2023 +0.052  2024 +0.079  +0.070  +0.114
M3  +trailing vol        2021 +0.173  2022 +0.115  2023 +0.088  2024 +0.101  +0.119  +0.049
M4  +volume ratio        2021 +0.173  2022 +0.115  2023 +0.088  2024 +0.102  +0.119  +0.000
M5  +bar range           2021 +0.174  2022 +0.115  2023 +0.088  2024 +0.102  +0.120  +0.000
M5  in raw $ space       2021 +0.180  2022 +0.135  2023 +0.112  2024 +0.138  +0.141
```

M0 is negative because a constant fitted on the *other* years mis-levels the
held-out year: the vol regime shifts (2022 is the expensive one). That level
shift is itself worth 6 points of R-squared, which is a warning about any
model carried across regimes.

Fitting within each year instead, so the level shift is removed and the
increments read as pure explained variance:

```
model            2021    2022    2023    2024    mean
time-of-day     0.0225  0.0181  0.0210  0.0243  0.0215
+prior-day      0.1170  0.0671  0.0589  0.0880  0.0828
+trailing vol   0.1778  0.1246  0.0939  0.1127  0.1272
+everything     0.1783  0.1247  0.0943  0.1132  0.1276
```

### The 60-minute horizon behaves the same

```
M1 tod  -0.048  |  M2 +day +0.062  |  M3 +vol +0.103  |  M4 +volratio +0.103
M5 log space   +0.103          M5 raw $ space   +0.123
```

## 44.8 Two findings inside the ladder

**(a) The intraday U is real but small — about 2% of the variance.** Fit
within-year, time-of-day dummies at 15-minute resolution explain
**R² = 0.0215** of `log |30-min move|`. The full model explains 0.1276. So
the other features add roughly **five times what the clock does**. The U is
a reliable shape and a poor predictor; knowing it is 10:15 tells you much
less than knowing what the last half hour actually did.

**(b) The volume ratio adds ZERO once volatility is in.** This is the most
useful thing in the note.

```
spec                                OOS R2 (30 min)
prior-day/session only                   +0.029
prior-day/session + volume ratio         +0.030      (+0.001)
prior-day/session + trailing vol         +0.120
prior-day/session + vol + volume ratio   +0.120      (+0.000)
volume ratio alone                       -0.056
time-of-day + volume ratio               -0.036
```

research/36-volume-decomposed-and-the-news-filter.md §36.2 is not wrong — volume genuinely sorts magnitude, $86 → $186
across its buckets. But it does so **entirely as a proxy for range**. Given
the trailing 6-bar range, ATR and realised vol, the volume ratio contributes
nothing measurable at either horizon. If the bot ever sizes on volume, it
should size on range instead: same information, and range is available
without depending on the exchange's volume field being clean.

## 44.9 The magnitude model, stated

Best model, 30-minute horizon:

```
log(|move| + 1) ~ time-of-day dummies (15 min)
                + log prior-day RTH range
                + log prior-day mean true range
                + log session-so-far range
                + log 6-bar range
                + log ATR(6)
                + log realised vol(6)
```

(`+ log volume ratio + log bar range` are in the fitted spec and carry
weight near zero; they are kept only so the reported number is the full
model rather than a post-hoc trim.)

```
OOS R2 (log space)     0.120     per year 0.174 / 0.115 / 0.088 / 0.102
OOS R2 (raw dollars)   0.141     per year 0.180 / 0.135 / 0.112 / 0.138
Spearman(pred, |move|) 0.400     out of sample, pooled
shuffled-target control -0.053   (collapses to the M0 baseline)
```

**Positive in all four years, at both horizons, in both target spaces.** The
weakest year, 2023 at 0.088, is still 1.7x what time-of-day alone can do
in the best year.

Out-of-sample decile calibration — the thing that actually matters for
sizing:

```
30-minute horizon                        60-minute horizon
decile      n   median$  mean$   p90$    decile  median$  mean$   p90$
   1    6,685      23      31      65       1       32      46     100
   2    6,684      32      41      87       2       44      58     119
   3    6,684      37      47      96       3       52      65     134
   4    6,684      43      53     107       4       57      72     149
   5    6,684      46      58     120       5       63      78     164
   6    6,685      53      65     133       6       73      88     184
   7    6,684      59      72     149       7       77      94     193
   8    6,684      68      82     168       8       93     112     228
   9    6,684      79      95     198       9      109     130     265
  10    6,685     114     140     286      10      145     181     371
```

**Monotonic in all ten deciles at both horizons**, with a 5.0x spread in
median move at 30 minutes and 4.5x at 60. That is the property research/36-volume-decomposed-and-the-news-filter.md
found in volume, reproduced with a better predictor and verified
out-of-sample rather than in-sample.

It also holds at the open, which is where the exclusions in most of this
project's indicators bite hardest:

```
subsample                       n        OOS R2   Spearman
bars 0-11  (09:30-10:30)     7,217        0.123      0.355
bars 12+   (10:30-16:00)    59,626        0.141      0.387
```

The model uses only 3-to-6-bar lookbacks plus prior-day features, so it is
live from about 09:45, not from 10:40 like anything built on ATR(14).

## 44.10 What this is for, and what it is not

It is not a trading signal. It says nothing about side — that is §44.2, and
§44.2 is empty.

It feeds **sizing**, which research/38-studying-the-losses.md §38.4 showed is where the leverage is:
a filter that skipped low-quality trades destroyed pass rate by cutting
trade frequency, while sizing preserves frequency and only reshapes
variance. A predictor with a monotonic 5x spread across deciles, stable in
four out of four years, is enough to make position size inversely
proportional to expected move.

The honest size of the effect, measured directly:

```
dispersion of |30-min move|      CV 1.008
same, after sizing 1/predicted   CV 0.860      -15%
```

A 15% cut in the relative dispersion of per-trade dollar outcomes, at zero
cost in trade count. That is a real but modest improvement, and it is
smaller than the 5x decile spread makes it sound — because dividing by the
prediction amplifies the quiet tail. The decile table is the fair picture;
the CV number is the fair size.

Two things that must be checked before any of this is wired to size:

- **research/24-consistency-inverts-sizing.md.** Sizing schemes in this project have previously interacted
  badly with the Topstep consistency rule. A variable-size scheme has to be
  scored against that rule, not just against variance.
- The model is fit on explore only. Applying it to sizing is still a
  decision made on discovery-sample evidence.

## 44.11 The count

```
directional configurations swept                        208
directional cells scored (n>=30)                        207
   of which clear the family ceiling (3.27)               0
   of which clear the ledger ceiling (4.05)               0
magnitude model specifications fitted                    14
   (nested ladder x 2 horizons, plus 2 target spaces;
    not directional trials, and not scored against a ceiling)
supplementary magnitude specs in results JSON             7 per horizon
project ledger after this note                       ~3,647
```

## 44.12 One hypothesis, pre-registered

Nothing passed, so nothing is claimed. But research/40-fair-value-gaps.md opened H6 on a
clustered gross t of +2.37, and the strongest cell here is comparable, has
more trades, and has a gradient running the right way in both the threshold
and the hold:

```
gross $/trade      hold 3   hold 6   hold 12   hold 24
mv12 > 1.0 ATR      +1.49    +2.09     +4.35     +3.19
mv12 > 2.0 ATR      +2.13    +3.18     +6.00     +5.93
```

Bigger threshold is better at every hold; longer hold is better out to 12.
Pre-registering costs nothing and is this project's mechanism for exactly
this situation — a tilt that exists and does not clear the ceiling.

> **H7b.** (RENUMBERED 2026-09-07 — collided with research/41-ict-smc-family.md's H7; see hypotheses.py)
>
> **H7b.** On MNQ RTH 5-minute bars, entering in the direction of a net move
> of >= 2 x ATR(14) over the prior 12 bars and holding 12 bars has positive
> expectancy net of the measured $3.22 round turn.
>
> Discovery sample: 18,034 trades over 1,031 sessions, gross +$105.02 per
> session, net +$48.70, clustered gross t = +2.47, win 50.6%, positive in
> 4 of 4 years.
>
> **Test.** Data after 2026-09-06 only — everything above is the discovery
> sample. **Decision:** t_gross_clustered > 3.0 AND n >= 500 trades AND
> gross positive in a majority of months AND it survives a session-level
> sign control.
> **Stop rule:** if n >= 500 is not reached by 2027-03-01, report
> underpowered.

**The caveat that must travel with H7.** The four years are +$31.86,
+$34.82, +$220.54 and +$133.66 gross per session, with per-year t of +0.49,
+0.34, +3.26 and +1.40. **2023 carries it.** H6 was explicitly defended on
the grounds that no single year carried it; H7 cannot be. That is a reason
to test it, not a reason to believe it.

## 44.13 Nothing is deployed

No directional result reached the bar. H7 is a test to run on future data,
not a candidate for the live path.

The magnitude model is not a trade rule and does not go live on its own.
Nothing in the live path changes.
