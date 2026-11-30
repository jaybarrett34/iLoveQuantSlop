# 47. The guru sweep — 620 configurations, one survivor, and it isn't a signal

2026-09-06. Four parallel backtests of the retail/"guru" strategy canon on
MNQ 5-minute RTH bars: 1,032 sessions, 79,293 bars, 2021-2024, at the
measured $3.22 round turn. All significance is gross P&L per session
(research/46-the-cost-artifact.md).

## 47.1 The tally

| family | cells | ceiling | passed | best \|t_gross\| |
|---|---|---|---|---|
| time-of-day / session structure | 105 | 3.05 | **0** | 2.52 |
| classic indicators | 92 | 3.01 | **0** | 2.59 |
| ICT / smart money concepts | 216 | 3.28 | **0** | 3.23 |
| volatility / microstructure | 207 | 3.27 | **0** | 2.57 |
| **total** | **620** | | **0** | |

Zero of 620. The ICT family's maximum of 3.23 across 108 configurations sits
against an expected max-of-noise of 3.28 — the largest result in the whole
family is what randomness predicts.

Pooled gross edge across the classic canon: **-$0.36/trade**. Across the
volatility continuation cells: **+$2.49/trade against $3.22 of cost.**

## 47.2 The cost artifact, four for four

Every sweep independently produced the research/46-the-cost-artifact.md artifact, and the magnitude
grew with trade frequency:

| sweep | cells "significant" on per-trade NET | on gross/session |
|---|---|---|
| classic indicators | 10-11 | **0** |
| ICT / SMC | 16 (max t = -6.14) | **0** |
| time-of-day | 29 | **0** |
| volatility / micro | **60 (max t = -13.23)** | **0** |

`mv12 ATR>1.0 fade` h=3 reads **t = -13.23** on per-trade net and
**t_gross = -2.33** scored correctly. That single cell would have been the
headline of an entire note.

Across all four families, **not one strategy is significantly negative on
gross** — so the "popular losers are tradeable inverses" thesis is dead. The
losses are the fee.

## 47.3 What is real but unharvestable

A **small, uniform continuation tilt** appears independently in two families:

- classic canon: fading is gross -$3.09/trade, following +$2.07
- volatility family: 51 of 56 continuation cells positive gross, gradient
  running the right way in both threshold and hold

Both survive drift removal and shared-trade objections. **The retail canon is
largely taught to fade something that genuinely trends.** But +$2.07 to
+$2.49 gross does not cover $3.22, so the effect is real and cannot be
collected at retail cost. That is the cleanest answer this project has to
"why do popular strategies lose."

Specific corpses worth naming: **silver bullet** (10:00 ET kill zone) tested
as a paired per-session difference — all |t| < 0.7, sign flips with hold.
**Squeeze / NR7 / inside-bar** is the flattest null in the sweep, max
|t_gross| = 1.67 over 64 cells. **Volume gating** changed nothing anywhere.

## 47.4 The one thing that works — and it is not directional

A **magnitude model**: predict the absolute size of the next 30-60 minute
move from information available at signal time. Validated leave-one-year-out
with whole-year blocks, so neither clustering nor target overlap can flatter
it.

```
30-min horizon   OOS R2 = 0.120 (log) / 0.141 (raw $)
per year         0.174 / 0.115 / 0.088 / 0.102     positive in all four
Spearman         +0.400
shuffled control  -0.053                            collapses, as it must
decile median    $23 -> $114   monotonic in ALL TEN deciles
60-min horizon   R2 = 0.103 / 0.123, rho +0.382
```

**This is the first result in this project that passes proper out-of-sample
validation.** It is not a trading signal — it says nothing about direction.
It says how big the next move will be, and it is right about that.

### Two findings inside it that overturn earlier notes

**Volume adds exactly 0.000 R2** once trailing range, ATR and realised vol
are included (+0.001 over prior-day features alone; -0.056 on its own).
research/36-volume-decomposed-and-the-news-filter.md said volume predicts magnitude — true, but volume is a *proxy for
range*, and range is the operative variable. **Size on range, not volume.**

**Time-of-day is ~2% of the variance** (within-year R2 0.0215 against 0.1276
for the full model). The intraday U from research/43-time-of-day.md is a reliable *shape* and a
weak *predictor*; the other features carry ~5x what the clock does. Both
things are true and they were easy to conflate.

### The honest limit on its usefulness

Sizing at 1/predicted cuts the coefficient of variation of per-trade dollar
outcomes from 1.008 to **0.860 — a 15% reduction**, much smaller than the 5x
decile spread suggests. Real, modest, and it interacts with the consistency
rule (research/24-consistency-inverts-sizing.md), which must be checked before it is used.

## 47.5 What this whole exercise established

1. **The retail canon has no directional edge on this instrument** at this
   timeframe, across 620 configurations and four independent families.
2. **Costs, not wrongness, are what kill it.** Gross edge is ~zero; the fee
   is the loss. This reproduces Barber et al.'s Taiwan result (research/45-why-they-lose.md:
   -7 bps gross, -23.9 bps net) on a different instrument three decades on.
3. **The one exploitable regularity is about magnitude, not direction** — and
   it feeds position sizing, which research/38-studying-the-losses.md already identified as the only
   lever that survives the frequency/deadline trade-off.
4. **Significance testing on net P&L manufactures findings.** Four sweeps,
   115 false positives between them, every one an artifact.

Nothing deployed. Nothing in the live path changed. H6 (FVG continuation)
and H7 (ATR momentum) remain pre-registered and unfunded; H7 carries an
explicit low prior because 2023 carries it.
