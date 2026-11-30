# 42. The classic indicators — nothing, in either direction

2026-09-06. The eight most widely taught retail setups, all on the shared
bench (`strategy_bench.py`), same data, same measured $3.22 round turn, same
session gates. 1,032 sessions, 79,293 RTH 5-minute MNQ bars, explore tranche
only. Code `classic_lab.py`, raw output `results/classic_indicators.json`.

**This note was re-scored after the bench was corrected.** The first draft
reported eleven cells at t < -3 and treated them as evidence that popular
rules are reliably wrong. Every one of them evaporated. §42.3 is the most
useful thing here.

## 42.1 What was swept, and the trial count

23 strategies x 4 holds (3/6/12/24 bars) = **92 cells**, all with n>=30, so
92 trials spent. Noise ceiling `sqrt(2 ln 92)` = **3.01**, and that ignores
the ~3,440 already spent (research/28-search-exhausted.md), so 3.01 is a floor on the bar, not the
bar.

```
1 MA crossover     (5,20) (9,21) (10,50) (20,50)                4
2 RSI 14           mean-reversion 30/70, momentum (inverse)      2
3 Bollinger 20,2   mean-reversion, breakout (inverse)            2
4 VWAP             fade extension >1.5*ATR, VWAP-bounce          2
5 MACD 12/26/9     signal-line cross                             1
6 ORB 15/30/60m    first break of the range, breakout and fade   6
7 S/R bounce       20- and 50-bar extreme retest + rejection     2
8 Gap              prior-session close vs today's open,
                   fade and continuation, any gap and >=10pt     4
```

Conventions, stated because they change the numbers:

- **Edge-triggered.** Level rules (RSI, Bollinger, VWAP, S/R) fire on the bar
  the condition first becomes true, not on every bar it holds. The literal
  taught version is level-triggered; edge-triggering is the more favourable
  reading.
- **Session-reset indicators.** The bench hands a strategy one session's bars,
  so MA(50) and MACD(26) warm up from 09:30 each day. A real MA(50) on 5-min
  bars spans sessions. `ma_cross_20_50` gets 1.4 trades per session as a
  result. Treat the long-MA rows as underpowered rather than tested.
- **Gap entry is 09:35.** The signal exists at bar 0, so entry is bar 1's open,
  not the 09:30 print.

## 42.2 How significance is measured, and why it is not the obvious way

Two errors, both fixed in `strategy_bench.run_sessions()`. The second bites
this family harder than any other, because these rules fire 3-5 times per
session:

1. **Clustering.** Trades inside one session overlap in time and share a
   regime, so they are not independent draws. Everything below is **one
   observation per session** (~1,032 of them). For this family the correction
   turns out to be small — see §42.3 — because edge-triggering already keeps
   these rules from re-firing on consecutive bars. It is applied anyway.
2. **Gross vs net.** A significance test on NET P&L partly measures the fixed
   $3.22 commission. A rule with no edge that trades four times a session
   produces a reliably negative net total every single day — that reliability
   is the fee, not the market. Significance is therefore computed on **gross**.

So the only number allowed to be called significant here is
`t_gross_clustered`. Net is reported alongside, for economics.

A useful consequence: on gross, a rule's inverse has exactly the **negative**
of its t. There is no separate inverse test. A cell below -3.01 *is* a real
inverse edge statistically; whether it is worth trading is then purely
economic — its gross must clear the $3.22 round turn.

## 42.3 The eleven "significantly negative" cells were the commission

Scored the naive way — per trade, on net — eleven cells came in at t <= -3.00,
and the obvious reading was that the retail canon is reliably wrong and its
inverse is worth something. Correcting the two errors one at a time isolates
which one did the damage:

```
cell                    trades/  gross $    naive    per-trade    per-session
                        session  /trade     net t     gross t      gross t
rsi_meanrev_30_70  h 3    4.0     -2.28     -4.87      -2.02        -1.89
vwap_reversion     h 3    3.6     -2.35     -4.60      -1.94        -1.80
vwap_reversion     h12    3.2     -7.11     -4.58      -3.15        -2.59
sr_bounce_20       h 3    5.3     -0.99     -4.55      -1.07        -0.97
vwap_reversion     h 6    3.5     -3.91     -4.34      -2.38        -2.12
sr_bounce_50       h 3    2.3     -5.06     -4.17      -2.55        -2.17
rsi_meanrev_30_70  h 6    3.8     -2.16     -3.63      -1.46        -1.29
rsi_meanrev_30_70  h12    3.4     -4.27     -3.46      -1.97        -1.65
sr_bounce_20       h 6    5.0     -1.01     -3.24      -0.77        -0.64
macd_cross         h 3    3.6     -0.27     -3.13      -0.24        -0.27
sr_bounce_20       h12    4.3     -2.65     -3.00      -1.36        -1.00
```

**None survives, and the mechanism is the commission, not the clustering.**
Going from column 4 to column 5 — removing the fixed $3.22 from the numerator —
does nearly all of the work. Going from column 5 to column 6 — de-clustering to
one observation per session — changes t by a factor of 0.90 to 1.36 on these
cells; across all 92 cells the median clustering factor is **1.00** and the
largest is 1.44. Edge-triggering had already stopped these rules re-firing on
adjacent bars, so there was less within-session overlap to correct than the
bench's 2-3x rule of thumb assumes. (That rule of thumb came from the
time-of-day sweep, whose buckets contain every bar in a window; it is not wrong,
it just does not describe this family.)

`macd_cross` h3 is the cleanest demonstration: naive t of -3.13, gross mean of
-$0.27/trade, corrected t of -0.27. It was measuring the fee and nothing else.
`sr_bounce_20` h3 is the same story at -$0.99 gross across 5.3 trades a session.
**The more often a null rule trades, the more reliably the commission shows up,
and the more significant it looks on net.** That is the entire artifact.

## 42.4 Headline: nothing passed, in either direction

```
cells clearing  +3.01 on gross per session:   0 of 92
cells below     -3.01 on gross per session:   0 of 92
```

The largest |t| in the entire sweep is 2.59. The extremes:

```
cell                       gross $/trade   gross $/session   t_gross
vwap_reversion       h12       -7.11           -22.88         -2.59
orb15_breakout       h24      +15.60           +15.60         +2.36
ma_cross_5_20        h24       +5.67           +12.62         +2.26
sr_bounce_50         h 3       -5.06           -11.55         -2.17
macd_cross           h24       +5.64           +11.77         +2.05
```

Pooled across the whole family, aggregated per session:

```
group              trades      gross $/trade   net $/trade   t_gross
all 92 cells       166,025        -0.36           -3.58       -0.91
canonical only     123,040        -0.74           -3.96       -0.93
```

Gross edge across the retail canon is **indistinguishable from zero**, and
what little there is points slightly the wrong way in the direction taught.

## 42.5 The full grid, gross $/trade with t_gross_clustered

```
                              h3              h6             h12             h24
ma_cross_5_20             -0.00(-0.00)  +1.14(+0.81)  +0.50(+0.29)  +5.67(+2.26)
ma_cross_9_21             -0.22(-0.18)  +0.13(+0.08)  +0.55(+0.26)  +3.15(+1.08)
ma_cross_10_50            +0.61(+0.19)  -2.18(-0.49)  -0.11(-0.02) +14.78(+0.75)
ma_cross_20_50            -2.84(-0.80)  -4.47(-0.94)  -1.82(-0.23) +29.64(+0.94)
rsi_meanrev_30_70         -2.28(-1.89)  -2.16(-1.29)  -4.27(-1.65)  -5.83(-1.41)
rsi_momentum_30_70        +2.28(+1.89)  +2.16(+1.29)  +4.27(+1.65)  +5.83(+1.41)
bollinger_meanrev         -0.17(-0.11)  -0.34(-0.16)  -2.44(-0.73)  -2.58(-0.49)
bollinger_breakout        +0.17(+0.11)  +0.34(+0.16)  +2.44(+0.73)  +2.58(+0.49)
vwap_reversion            -2.35(-1.80)  -3.91(-2.12)  -7.11(-2.59)  -2.81(-0.60)
vwap_bounce               -0.44(-0.29)  +1.08(+0.49)  +5.32(+1.73)  +3.64(+0.82)
macd_cross                -0.27(-0.27)  +0.16(+0.12)  +1.10(+0.65)  +5.64(+2.05)
orb15_breakout            -0.54(-0.17)  -0.09(-0.02)  +3.57(+0.69) +15.60(+2.36)
orb15_fade                +0.54(+0.17)  +0.09(+0.02)  -3.57(-0.69) -15.60(-2.36)
orb30_breakout            -0.24(-0.09)  +2.51(+0.69)  +2.37(+0.50)  +8.19(+1.31)
orb30_fade                +0.24(+0.09)  -2.51(-0.69)  -2.37(-0.50)  -8.19(-1.31)
orb60_breakout            -0.12(-0.05)  +1.59(+0.50)  +8.22(+1.96)  +8.03(+1.41)
orb60_fade                +0.12(+0.05)  -1.59(-0.50)  -8.22(-1.96)  -8.03(-1.41)
sr_bounce_20              -0.99(-0.97)  -1.01(-0.64)  -2.65(-1.00)  -2.34(-0.53)
sr_bounce_50              -5.06(-2.17)  -5.53(-1.38) -11.78(-1.64) -36.85(-2.16)
gap_fade                  +0.75(+0.20)  -2.44(-0.51)  -2.53(-0.41)  -4.88(-0.64)
gap_continuation          -0.75(-0.20)  +2.44(+0.51)  +2.53(+0.41)  +4.88(+0.64)
gap_fade_10pt             -0.59(-0.15)  -3.66(-0.72)  -3.24(-0.50)  -4.44(-0.55)
gap_continuation_10pt     +0.59(+0.15)  +3.66(+0.72)  +3.24(+0.50)  +4.44(+0.55)
```

The exact mirror rows (RSI, Bollinger, ORB, Gap) are the algebra of gross
scoring, not a coincidence: those pairs are sign inverses of each other.

**Cost context.** At hold 3, every cell but one (`sr_bounce_50`, -$5.06) is
inside +/-$3.00 gross, and most are inside +/-$1.00. The round turn is $3.22.
At the shortest hold the entire canon is trading inside its own transaction
cost, which is why the naive net scoring looked so decisive and meant so
little.

## 42.6 The fade/follow tilt: visible in the means, not significant

A **post-hoc decomposition of the 92 cells already counted**, not new trials:
no new rule is defined, the same trades are re-grouped by stance rather than by
indicator.

```
group              trades    gross $/trade   net $/trade   t_gross
fade               78,107       -3.09          -6.31        -2.13
follow             87,918       +2.07          -1.15        +2.05
unpaired fade      35,122       -3.26          -6.48        -1.94
unpaired follow    44,933       +1.22          -2.00        +1.33
```

("Unpaired" excludes the strategies swept in both directions, whose
contributions to the two rows are equal and opposite by construction.)

Per family, gross per trade: MA crossover +$0.85 (t=+0.70), MACD +$1.15
(t=+0.98), VWAP -$1.43 (t=-1.04), S/R bounce -$2.78 (t=-1.39); RSI, Bollinger,
ORB and Gap are exactly 0.00 because each was swept both ways.

The direction of this is consistent — 8 of the 9 unpaired strategies have the
sign their stance predicts, the exception being `ma_cross_20_50` at -$1.74 and
t=-0.36 — and it survives removing the market's own upward drift (the
always-long trade is worth +$0.27 to +$3.53 gross depending on hold; subtracting
it at the matched hold moves fade from -$3.09 to -$3.00 and follow from +$2.07
to +$2.02 — `by_side.*_BOTH_drift_neutral` in the JSON — because both groups
are near-balanced long/short, 45,698 long against 42,220 short for follow). But **t=+2.05
against a ceiling of 3.01 is not a result**, and the side-by-side breakdown is
weaker still (follow-long +$2.86 at t=+1.50 drift-neutral, follow-short +$1.10
at t=+0.54).

The honest statement: the sweep is *consistent with* a small momentum tilt worth
around $2/trade gross, which would not cover the $3.22 round turn even if it
were real. It does not establish one.

## 42.7 The five cells worth naming, and their controls

Nothing cleared the ceiling, so the sign-shuffled control was run on the three
most negative and three most positive cells as a diagnostic. This control is
now also session-level: same trades, same clustering, random directions.

```
cell                      dir       t_gross   ctl p95   ctl max   net $/session  yrs+
vwap_reversion   h12   inverse       +2.59     +1.46     +3.22       +12.52       4/4
orb15_breakout   h24   as taught     +2.36     +1.89     +2.86       +12.38       4/4
ma_cross_5_20    h24   as taught     +2.26     +1.57     +2.44        +5.45       4/4
sr_bounce_50     h 3   inverse       +2.17     +1.93     +2.87        +4.20       4/4
macd_cross       h24   as taught     +2.05     +1.70     +2.36        +5.05       4/4
```

All five beat their single-trial control p95 and **none beats its control
max**, let alone the 3.01 multiple-comparison ceiling. Every one is positive in
all four years, but no individual year exceeds t=+2.17 either:

```
                       2021    2022    2023    2024      (gross $/session)
vwap_reversion inv    +22.6   +37.8   +15.9   +15.3
orb15_breakout        +16.6   +15.8   +11.4   +18.6
ma_cross_5_20          +2.3   +26.8   +11.1   +10.0
macd_cross             +2.0   +29.1    +6.9    +9.0
```

Two things are visible. **Everything long-hold and trend-shaped is carried by
2022** — the MA and MACD rows are essentially a 2022 result with three quiet
years around them. `orb15_breakout` is the exception, flat across all four
years, which is why it is the only candidate here worth remembering.

`vwap_reversion` inverted (buy the extension away from VWAP rather than fade
it) has the largest |t| in the sweep and is not monotone in hold: -$2.35,
-$3.91, -$7.11, -$2.81 gross for the taught direction, so the h24 cell
contradicts h12. research/36-volume-decomposed-and-the-news-filter.md called that non-monotonicity the mark of a fitted
result, and it applies.

## 42.8 What this says about the retail canon

- **Nothing in the canon is significant on MNQ 5-min RTH, in either
  direction.** Not one of 92 cells clears +/-3.01 on gross per session. The
  best is 2.59.
- **The "popular strategies are reliably wrong" story does not survive correct
  scoring.** All eleven candidate negatives were the commission being
  reliable. That claim is easy to make and, on this data, false. The same correction
  should be applied to research/40-fair-value-gaps.md §40.2, which made it about FVG retracement.
- **The canon's gross edge, pooled, is -$0.36/trade** — zero, with a whisker of
  the wrong sign in the direction actually taught.
- The fade/follow tilt is the only structure worth remembering, it is
  consistent across families and survives drift removal, and at roughly
  $2/trade gross it would **still not pay a $3.22 round turn** if it were
  established. It isn't.

## 42.9 No hypothesis is registered

Nothing here clears the pre-registration standard used in research/40-fair-value-gaps.md §40.4.
`orb15_breakout` at hold 24 is the only cell with a stable four-year profile
and a positive net ($12.38/session), and at t=+2.36 against 3.01 it does not
earn a sealed-data read. Writing it down would spend a trial on a coin flip.

**Nothing is deployed. Nothing in the live path changes.** The account-state
argument from research/40-fair-value-gaps.md §40.6 is unchanged: the Combine's remaining room is a
few dozen points, and any live run there ends before it can mean anything.
