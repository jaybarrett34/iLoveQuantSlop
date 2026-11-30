# 43. Time of day — direction is empty, volatility is the most stable thing in the dataset

2026-09-06. Calendar effects are among the better-documented anomalies in the
literature, so unlike the pattern families this project has swept, this one had
a real prior of being non-empty. It is non-empty — but not in the dimension a
strategy would want.

Code: `time_of_day_lab.py`. Data, session gating and the measured $3.22 round
turn all come from `strategy_bench`. Explore tranche only: 1,032 sessions,
79,293 RTH 5-minute bars, 2021-01-04 .. 2024-12-31.

## 43.1 Two accounting fixes this family needs

**Clustered t.** "Long every bar in the 14:00 bucket, hold 12" counts each
5-minute move up to twelve times in the same direction. `stat()` treats those
as independent and inflates t by roughly sqrt(overlap). Every cell below is
also scored by summing PnL per SESSION and taking t over ~1,032 independent
sessions. The two columns differ by 2-3x, and the clustered one is the real
one. Example, the strongest cell in the whole sweep:

```
14:30-14:55  hold 1   t_bench +3.51   t_clustered +2.52
```

Anything reported against a noise ceiling using the bench t in an overlapping
sweep is over-reporting by about that factor.

**Gross vs net.** "Is there drift at 12:30" is a question about GROSS drift.
Net of $3.22 on a hold-1 trade in the quietest bucket of the day, t is below
-3 *no matter what the drift is*, because the cost is large relative to the
bar's standard deviation. The first version of this sweep produced 29 "cells
beyond the ceiling", all negative, all of them nothing but the cost. Scored on
gross the count is **zero**. That artifact is worth remembering: in a low-
volatility bucket, net t measures the commission, not the market.

## 43.2 Trials and ceiling

```
time-of-day drift          13 buckets x 4 holds        52
mean reversion by bucket   13 buckets x 2 holds        26
opening drive / GHLZ                                    5
power hour                                              3
day of week                                             5
first bar / last bar                                    4
overnight gap              3 thresholds x 2 horizons    6
pooled unconditional long  4 holds                      4
                                                      ---
TOTAL                                                  105
```

Short is the exact sign flip of long, so it is counted once, not twice.
Noise ceiling sqrt(2 ln 105) = **3.05**. Project ledger is ~3,440 (research/28-search-exhausted.md)
plus research/40-fair-value-gaps.md's 24, so the honest cumulative ceiling is higher still.

## 43.3 Directional result: nothing, in any bucket, at any hold

Gross $ per trade, bench t, clustered t:

```
bucket           h=1                 h=3                 h=6                 h=12
09:30-09:55   +0.07 +0.06 +0.05   -0.83 -0.52 -0.30   -1.37 -0.68 -0.35   -3.04 -1.18 -0.57
10:00-10:25   -0.80 -0.87 -0.65   -0.78 -0.62 -0.35   -2.19 -1.35 -0.65   -1.15 -0.55 -0.24
10:30-10:55   -1.08 -1.35 -1.00   -0.85 -0.76 -0.43   +0.37 +0.26 +0.13   +3.46 +1.91 +0.84
11:00-11:25   +1.47 +2.13 +1.58   +2.30 +2.40 +1.37   +3.87 +3.14 +1.53   +3.10 +1.93 +0.86
11:30-11:55   +0.88 +1.39 +1.02   +0.59 +0.69 +0.38   -0.07 -0.06 -0.03   +0.96 +0.64 +0.29
12:00-12:25   -0.25 -0.43 -0.31   +0.44 +0.54 +0.30   +0.60 +0.56 +0.28   +1.43 +0.98 +0.44
12:30-12:55   -0.12 -0.23 -0.17   +0.46 +0.59 +0.33   +0.88 +0.84 +0.40   +2.75 +1.82 +0.79
13:00-13:25   +0.48 +0.82 +0.60   +0.81 +0.97 +0.54   +1.80 +1.62 +0.75   -0.08 -0.05 -0.02
13:30-13:55   +0.21 +0.36 +0.26   -0.61 -0.72 -0.41   -1.62 -1.40 -0.67   +3.38 +2.16 +0.96
14:00-14:25   -0.41 -0.64 -0.49   +1.12 +1.27 +0.75   +4.63 +3.88 +1.92   +6.84 +3.98 +1.75
14:30-14:55   +2.43 +3.51 +2.52   +3.33 +3.44 +1.83   +3.54 +2.73 +1.28   +0.37 +0.20 +0.09
15:00-15:25   -0.45 -0.71 -0.52   -1.40 -1.56 -0.88   -3.49 -2.77 -1.33          n<30
15:30-15:55   -1.47 -1.81 -1.37   -2.75 -1.94 -1.31          n<30                n<30
```

**Zero of 52 cells clears 3.05 on clustered gross t; the largest is +2.52.**
Pooled across all buckets (unconditional long, every bar) gross drift is
+$0.09 to +$1.70 per trade — i.e. the index's own 2021-2024 upward drift,
nothing more, and it is worth less than the round turn at every hold.

The two cells with the right *shape* — 11:00-11:25 positive at all four holds,
14:00-14:25 rising monotonically with hold — are the ones research/40-fair-value-gaps.md would have
flagged as mechanism-like. They fail on stability. And the single best cell
fails hardest:

```
14:30-14:55 hold 1, mean net $/session by year
2021  +$0.94   t=+0.11
2022  +$9.29   t=+0.57
2023  -$3.89   t=-0.42
2024 -$25.49   t=-2.53
```

The best cell in a 105-trial sweep of a family with a genuine prior is
positive in two years and significantly negative in the most recent one. This
is exactly the failure mode the brief warned about, and it is the reason the
per-year column was mandatory.

**The sign-shuffled control passes these cells, and that is not a reprieve.**
Run on the three largest gross-t cells, `strategy_bench.shuffled_control`
returns:

```
drift          14:30-14:55 h=1   observed t_bench -1.15   shuffled p95 -2.88  max -2.24
drift          14:00-14:25 h=6   observed t_bench +1.18   shuffled p95 -0.84  max -0.35
mean-reversion 15:30-15:55 h=1   observed t_bench -1.31   shuffled p95 -2.58  max -1.75
```

All three beat their own shuffle outright. They must: the shuffle asks "is
this t large *for these trades*", and a gross bench t near 3.5 on 6,000 trades
is large for any fixed trade set. It does not ask "is this t large *for the
best of 52*", which is what the ceiling asks, and it inherits the bench t's
overlap inflation. The expected maximum of 52 independent N(0,1) draws is
about 2.3-2.5; the observed clustered maximum is 2.52. The shuffle is a
necessary check that these cells pass and a sufficient one that they do not
exist — the ceiling and the 2024 t=-2.53 are what kill them.

## 43.4 The specific claims, one by one

**Opening drive vs fade** (sign of 09:30-09:55, enter 10:00 open):

```
-> 10:25 close   n=997  gross +$2.23  t_gross +0.56  yrs+ 2/4
-> 11:55 close   n=997  gross +$8.24  t_gross +1.17  yrs+ 4/4
-> 15:55 close   n=997  gross +$9.27  t_gross +0.85  yrs+ 3/4
```

Continuation, not fade — but t below 1.2. Fade is the exact sign flip and is
therefore weakly *wrong*, which is the same shape as research/40-fair-value-gaps.md's retracement
result, just far weaker.

**Market intraday momentum** (Gao, Han, Li & Zhou, JFE 2018: on SPY the sign
of the first half hour predicts the last half hour). Tested directly:

```
sign(09:55c - 09:30o) -> long/short 15:30o..15:55c
  n=997  gross -$5.35  t_gross -1.65  win 45%  positive in 0 of 4 years
  2021 -$6.93   2022 -$2.83   2023 -$4.84   2024 -$6.79   (gross $/session)
```

**It is negative in all four years on MNQ.** Not significant (|t| 1.65 vs a
3.05 ceiling), and a session-level sign-shuffle puts p05 at -2.46 with the
observed at -2.64 on net, so it is at the edge of its own control and no
further. But the direction is consistently opposite to the published equity-
ETF result, and the second GHLZ predictor (15:00-15:25 -> last half hour) is
+$3.73 gross, t +1.15, positive in 2 of 4 years — i.e. nothing. If intraday
momentum was ever in the NASDAQ future, it is not here in 2021-2024.

**Power hour.** No directional edge. Long 15:30 -> close is gross -$2.56,
t_gross -0.79, positive in 0 of 4 years; the short side is therefore mildly
favoured on gross but nets -$0.66/session and t -0.20. Power hour is
interesting for volatility (§43.5), not for drift.

**Lunch mean reversion.** Fading the previous bar is flat everywhere. Gross $
per trade ranges from -$0.60 to +$2.15 across all 26 cells, and 24 of 26 have
|clustered gross t| below 1.7. Mean reversion is *not* better in the
11:30-13:30 window than elsewhere — the lunch cells sit in the middle of the
pack at hold 1 (clustered gross t: +1.13 at 11:30, +1.29 at 12:00, +0.48 at
12:30, -0.18 at 13:00). The claim that "chop means fade it" gets no support:
what is genuinely lower at lunch is the range (§43.5), and a smaller range
means the fixed $3.22 eats a larger fraction of whatever reversion exists.

The one cell that stands out is the *last* half hour, not lunch:
15:30-15:55 hold 1, gross +$2.15, clustered gross t +2.55 — below the 3.05
ceiling, and it comes with a contradiction. The single-bar test in the same
window (below) says the 15:50 bar *continues* into 15:55 with an almost
identical +2.56. Two opposite reversion signs at the same strength in the same
30 minutes is the signature of noise, not of a mechanism.

**Day of week.** The one cell that looks like a finding, and the cleanest
illustration in this note of why per-year reporting is not optional:

```
Mon long 09:30->close   n=184  net +$48.88  t=+2.03  win 58%  yrs+ 4/4
  2021 n=47  +$12.81  t=+0.27
  2022 n=45  +$22.97  t=+0.37
  2023 n=44 +$124.97  t=+4.18     <-- the entire effect
  2024 n=48  +$38.72  t=+0.87
```

"Positive in 4 of 4 years" and t=+2.03 — and it is one year. Strip 2023 and
Monday is +$24/session with t under 0.6. A session-level sign shuffle puts the
observed +2.03 between p95 (+1.72) and max (+3.31): about a p=0.04 draw, which
is exactly what picking the best of five weekdays produces, and the per-year
breakdown says which kind of draw it was. It fails the ceiling (3.05) and it
fails inspection. Nothing
here. Tue/Wed/Thu/Fri are -$5.98, -$22.18, -$18.41, +$15.65, all |t| < 0.8.
Day-of-week volatility is *not* quite flat: 16.4 / 16.6 / 17.9 / 17.8 / 17.5 bp
for Mon..Fri. Wed+Thu average about 7% above Mon+Tue, Welch t = +2.44 (Wed vs
Mon alone, +1.89), and the direction holds in all four years (ratios 1.056,
1.044, 1.120, 1.111). Below the 3.05 ceiling, and 7% is small next to the 2.2x
intraday swing in §43.5, so it is not a sizing input — but it is a real
gradient, not zero.

**First and last bar.** The 09:30 bar is genuinely unusual in size (§43.5) but
carries no directional information: continuing its sign from the 09:35 open
gives gross +$4.97 / +$10.91 / -$2.55 at holds 5 / 11 / 76, clustered gross t
+1.11 / +1.85 / -0.21, positive in 2 / 3 / 1 years. The 15:50 bar carries the
largest single-trial statistic in the note — continuing its sign into the
15:55 bar is gross +$3.78, clustered gross t +2.56 on n=993 — and it is one
year:

```
2021 +$4.03/session t=+1.45    2022 -$0.62 t=-0.19
2023 -$0.47       t=-0.19      2024 -$0.70 t=-0.22
```

Positive in 1 of 4 years, below the ceiling, and net of cost it is +$0.56 per
trade at t=+0.38. Nothing.

**Overnight gap.** Gap = today's 09:30 open minus the prior session's 15:55
close. The 12 largest |gap| dates are all real macro dates (2024-08-05 yen
carry unwind, 2022-02-24 invasion, 2022-11-10 CPI, 2024-09-19 FOMC), no
quarterly roll dates among them, so the continuous contract is not injecting
phantom gaps.

```
gap CONT |gap|>=0   -> 15:55c  n=997  gross +$9.13  t_gross +0.75  yrs+ 3/4
gap CONT |gap|>=10  -> 15:55c  n=916  gross +$6.51  t_gross +0.51
gap CONT |gap|>=25  -> 15:55c  n=791  gross +$7.91  t_gross +0.57
gap CONT |gap|>=0   -> 09:55c  n=997  gross -$1.46  t_gross -0.30  yrs+ 1/4
```

Non-monotonic in the threshold, |t| under 1 everywhere. The overnight gap does
not predict the RTH session in either direction. (Fade is the sign flip.)

## 43.5 The volatility profile is real, huge, and stable in every year

This is the finding. Mean bar range as a fraction of price (bp), one
observation per session per bucket, 998 full sessions:

```
bucket          range bp   vs 09:30   rel vol   |ret| bp     2021   2022   2023   2024
09:30-09:55       28.51      1.000     2.234      14.27     25.18  42.21  24.98  21.61
10:00-10:25       24.01      0.842     1.707      11.81     19.94  34.95  21.74  19.41
10:30-10:55       20.26      0.711     1.333      10.12     17.21  28.93  18.35  16.53
11:00-11:25       17.84      0.626     1.085       8.77     15.15  26.19  15.83  14.18
11:30-11:55       15.92      0.558     0.898       7.87     13.54  23.27  14.13  12.71
12:00-12:25       14.72      0.517     0.770       7.15     12.30  22.01  12.88  11.70
12:30-12:55       13.56      0.476     0.669       6.58     10.99  19.84  11.99  11.41
13:00-13:25       13.99      0.491     0.674       6.84     11.43  20.35  12.72  11.45
13:30-13:55       13.23      0.464     0.624       6.46     10.55  19.55  11.90  10.93
14:00-14:25       15.05      0.528     0.705       7.30     11.88  23.02  13.36  11.94
14:30-14:55       14.83      0.520     0.685       7.22     11.37  23.05  13.52  11.38
15:00-15:25       15.10      0.530     0.712       7.29     11.81  23.42  13.56  11.59
15:30-15:55       17.28      0.606     0.902       8.68     14.64  25.94  14.34  14.16
```

The classic U, and the volume column tracks it one-for-one — which ties
directly to research/36-volume-decomposed-and-the-news-filter.md: volume predicts MAGNITUDE, and time of day predicts
volume.

Four independent checks that this is not fitted:

1. **Rank stability.** Ranking the 13 buckets by range within each year
   separately, six of the thirteen get the *identical* rank in all four
   years: 09:30 is 13th (loudest) in 2021, 2022, 2023 and 2024; 10:00 is 12th
   in all four; 10:30 11th in all four; 11:00 10th in all four; 13:30 is 1st
   (quietest) in all four; 15:30 is 9th in all four. Only the flat middle of
   the curve shuffles.

2. **Permutation control.** Shuffling bucket labels *within each session* (500
   reps) — the exact null "time of day carries no information about range" —
   gives a spread of bucket means with p95 = 1.05 bp and max = 1.32 bp. The
   observed spread is **15.27 bp**, more than 11x the largest value the null
   ever produced.

3. **Single-session reliability.** Of 998 sessions, the 09:30-09:55 range
   exceeds the lunch mean range in **99.3%**, and the 15:30-15:55 range
   exceeds the 13:30-13:55 range in **82.7%**. This is not a pooled average
   that dissolves day by day; it is a property of essentially every session.

4. **Magnitude.** The ratios are big enough to matter:
   ```
   lunch (11:30-13:25) / open (09:30-09:55)  =  0.510
   last 30m (15:30-15:55) / open             =  0.606
   quietest (13:30-13:55) / loudest (09:30)  =  0.464
   ```

First and last bar, descriptively:

```
09:30 bar   range 36.06 bp   volume 3.10x the session mean
15:55 bar   range 19.53 bp   volume 1.30x
all others  range 16.98 bp
```

The 09:30 bar is a **2.1x** range outlier and a 3.1x volume outlier. That is
the "unusual property" of the first bar — size, not direction.

## 43.6 What this is good for

Nothing directional is deployable and nothing is registered as a hypothesis;
105 trials, zero cells above the ceiling on gross, and the best one is
negative in 2024.

The volatility profile is a *sizing and gating* input, not a signal, in the
same category as research/36-volume-decomposed-and-the-news-filter.md's volume-magnitude result:

- A fixed stop distance is worth ~2x more of the bar's range at 13:30 than at
  09:30. Any fixed-tick stop is silently a different strategy at different
  times of day. Time-normalising it is free and strictly better-founded than
  anything in §43.3.
- Fixed $3.22 cost against a 13.2 bp bar at 13:30 versus a 28.5 bp bar at
  09:30 means the cost hurdle in range terms is **2.2x higher at lunch**. Any
  short-hold rule should be evaluated per bucket for this reason alone, and
  the flat mean-reversion grid in §43.4 is partly this effect.
- The 09:30 bar should be treated as its own regime rather than as bar 1 of
  78.

None of that changes the live path today. It changes how the next thing that
does get deployed should be sized.

> **No H7 is registered from this note.** Registering the best of 52
> overlapping cells at clustered t=+2.52 against a 3.05 ceiling, when that
> cell is t=-2.53 in the most recent year, would be exactly the mistake
> research/27-tranche-correction.md already made once.

## 43.7 Method notes

- Entry is bar i+1's open, exit is the close of bar i+1+hold; buckets are
  labelled by the ENTRY bar's clock time. The 09:30 bucket therefore has
  entries at 09:35-09:55 only — there is no prior bar to signal on at 09:30.
- 34 shortened sessions (holiday 09:30-13:00 closes and the 13:15 half days
  after Thanksgiving / before July 4 / Christmas Eve) are excluded from every
  session-level test by requiring exactly 78 bars; 998 of 1,032 sessions
  qualify. Bar-level tests keep them — trades never cross a session boundary
  either way.
- Raw output: `results/time_of_day.json`.
