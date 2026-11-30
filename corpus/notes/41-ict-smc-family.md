# 41. The ICT / Smart-Money-Concepts family — 216 trials, nothing survives

2026-09-06. Follow-on from research/40-fair-value-gaps.md. Six named ICT patterns, each tested in
**both** directions, because research/40-fair-value-gaps.md §40.3 suggested the popular direction can
be the losing one.

Code: `ict_lab.py`. Raw: `results/ict_family.json`. All scoring, costs, data
and session gating come from `strategy_bench.py` — nothing here has its own
backtest.

```
79,293 RTH 5-minute MNQ bars   1,032 sessions   2021-01-04 .. 2024-12-31
explore tranche only            cost $3.22/round turn (measured, research/32-exit-slippage-was-never-measured.md)
100 distinct configurations x 2 directions + 8 calibration pairs = 216 cells
noise ceiling, this family alone : t = 3.28
noise ceiling, project ledger    : t = 4.05   (~3,440 prior trials, research/28-search-exhausted.md)
```

**Scoring convention.** Significance is `t_gross_clustered` from
`strategy_bench.stat_sessions()`: GROSS P&L, **one observation per session**.
Net P&L is reported separately, for economics only. This note was first drafted
on the per-trade net t and every "significant" result in that draft evaporated
under the correction — see §41.2, which is the most useful part of it.

## 41.1 Headline: zero cells clear the ceiling, and the maximum is exactly noise

```
cells clearing the ceiling on per-trade NET t   : 16   (all 16 NEGATIVE)
cells clearing it on t_gross_clustered, positive:  0
cells clearing it on t_gross_clustered, negative:  0

max |t_gross_clustered| over 108 distinct configurations : 3.23
expected max |t| for 108 independent nulls, two-sided    : 3.28
```

**The largest thing in the family is smaller than what noise gives you for
free.** Against the project ledger ceiling of 4.05 it is not remotely close.

| group | cells | max &#124;t_gross_clustered&#124; | verdict |
|---|---|---|---|
| sweep | 40 | **1.02** | nothing |
| breaker | 24 | **1.27** | nothing |
| order_block | 24 | **1.29** | nothing |
| hour_ORB15 (silver bullet) | 36 | **1.51** | nothing |
| po3 | 16 | 2.15 | below ceiling |
| judas | 24 | 2.45 | below ceiling |
| fvg_calib (research/40-fair-value-gaps.md replication) | 16 | 2.66 | below ceiling |
| hour_FVG1 (silver bullet) | 36 | 3.23 | below ceiling, 2/4 years |

Because every configuration ran in both directions, the 216 cells are 108
mirrored pairs and the pooled gross mean is $0.00 by construction. The pooled
net mean is -$3.22 — exactly the cost — in **every single group**.

## 41.2 🚨 The correction: 16 "significant" results were the commission

The first draft of this note scored significance per trade on net P&L, and led
with results like:

```
SWEEP N=6 W=1 reversal  h=3   n=12,645   net -$3.89/trade   per-trade net t = -6.14
```

t = -6.14 across 12,645 trades reads like the most solid finding in the
project. It is an artefact, for two compounding reasons:

1. **Net, not gross.** That sweep rule fires 12.25 times a session and pays
   $3.22 every time. A t-test on net P&L then detects the *commission* with
   enormous confidence and says nothing about whether the rule predicts
   anything. Gross for this cell is -$8.25/session.
2. **Per trade, not per session.** Twelve trades from the same session overlap
   in time and share a regime. They are one observation, not twelve.

Scored correctly the same cell is **t_gross_clustered = -0.97**. Nothing.

```
                                  per-trade net t    t_gross_clustered
SWEEP N=6  W=1 reversal   h=3          -6.14              -0.97
SWEEP N=12 W=1 reversal   h=3          -5.26              -0.95
OB atr>=1.0 continuation  h=3          -4.15              -0.67
FVG gap>=0 retracement    h=12         -6.17              -2.66
```

**All 16 cells that cleared the ceiling on the old statistic were negative, and
every one of them was cost drag.** That is the same pattern the classic-
indicator sweep found (29 of 105) and the same one that forced the §40.7
retraction of research/40-fair-value-gaps.md's headline. Three independent discovery attempts, one
failure mode.

The corollary matters for the whole "the guru version is backwards, so invert
it" idea. **Inverting pays the round turn twice**: the inverse of a rule
earning `m` earns `-m - $6.44`. A rule must lose more than $6.44/trade *gross*
before flipping it is worth anything. 38 of 216 cells are below -$6.44 on net;
**none** is below it on gross. The sweep's inverse loses too (-$2.55/trade), as
it must when gross is ~zero and both sides pay the toll.

Calibration: this lab replicates research/40-fair-value-gaps.md's numbers exactly, both the original
per-trade figures and the §40.7 corrected ones —

```
FVG gap>=5 CONTINUATION  h=3   gross +$17.00/session  net -$10.59  T = +1.96
FVG gap>=5 CONTINUATION  h=24  gross +$48.80/session  net +$28.07  T = +2.37
```

— which is the check that this harness and the corrected bench agree.

## 41.3 What each strategy did

**1. ORDER BLOCK — nothing. max |T| = 1.29 over 24 cells.**
Defined causally: a candle at bar *k* is an order block only once bars
*k+1..k+3* have produced a close displacing >= N x ATR(6) past it and clearing
its far side (N in {1.0, 1.5, 2.0}). The block enters the live-zone list at
*k+3* — the first bar at which it is knowable — and can only be traded on a
later return. A zone is consumed on first touch whether it holds or fails, so
order blocks and breakers never share a trade. Within-session ATR(6), not
ATR(14), because ATR(14) does not exist before 10:40 and would delete the
opening drive where displacement actually lives.

**2. LIQUIDITY SWEEP — nothing, and it is the weakest group in the run.
max |T| = 1.02 over 40 cells.** New N-bar extreme that closes back inside
(N in {6,12}, reclaim within 1 or 2 bars), plus a prior-session-high/low
version, which is the canonical ICT liquidity pool. The prior-day version fires
0.75 times a session and is weaker still. This is the pattern with the loudest
retail following and it is indistinguishable from zero in both directions.

**3. BREAKER BLOCK — nothing. max |T| = 1.27 over 24 cells.** An order block
violated by a close through it, then retested from the far side.
`BREAKER atr>=1.5` with-the-break at hold 24 shows net +$5.94/trade on n = 633
— which is 2/4 years and T = +1.27. Noise.

**4. SILVER BULLET — 10:00-11:00 ET is not directionally special.**
The claim is a *difference* claim, so it is tested as a difference, **paired
per session on gross**: for each session, `d = gross(10:00 bucket) - mean
gross(the other five buckets)`. Pairing removes the day effect; each bucket
rule fires at most once per session, so there is no within-bucket clustering.

```
rule    hold   paired sessions   10:00 gross   diff vs other buckets      t
ORB15     3        1,002           -$3.23            -$1.95           -0.60
ORB15     6        1,002           +$0.48            +$2.70           +0.64
ORB15    12        1,002           +$0.49            +$2.00           +0.37
FVG1      3          973           +$0.58            -$0.66           -0.22
FVG1      6          973           +$0.43            -$0.69           -0.18
FVG1     12          972           +$1.31            -$3.30           -0.67
```

**Six independent difference tests, all |t| < 0.7, and the sign flips with the
hold.** (The ICT/INVERSE rows are exact mirrors of each other, so they are six
tests, not twelve.) Two structurally different rules — a first-15-minute range
break and a first-FVG — and neither can see anything special about the window.
If the Silver Bullet hour had the directional properties claimed for it, it
would not be invisible to both.

Holds were capped at 12 here because hold 24 truncates the afternoon buckets:
the bench drops trades that would cross the session close.

The largest |T| in the whole run, 3.23, is `FVG1 13:00 with-the-gap hold 12` —
a bucket that is **not** the Silver Bullet window, found inside a 36-cell
search in which no bucket differs from any other. Its per-year is
2021 -$10.74, 2022 +$29.27, 2023 +$21.14, 2024 -$3.23: **2 of 4 years, sign-
flipping, below the 3.28 ceiling for its own family.** That is what the ceiling
exists to reject.

**5 & 6. JUDAS SWING and POWER OF 3 — one mechanism, and the ICT direction is
the losing one.** Both operationalise "the first move is a fake-out": Judas
fades the sign of the first 15/30/60 minutes; Power-of-3 fades the first break
of the 30/60-minute opening range. They are the same bet, written up together.

```
                        h=3      h=6      h=12     h=24   yrs+   T(best hold)
JUDAS 15min  FOLLOW    +1.40    +3.36    +6.99   +11.90   4/4       +2.06
JUDAS 60min  FOLLOW    -0.49    +0.03    +3.51   +11.53   4/4       +2.45
ORB   30min  FOLLOW    -0.36    +0.50    +5.08   +10.21   3/4       +2.12
ORB   60min  FOLLOW    -3.36    -1.03    +5.93    +5.89   4/4       +2.15
                                                    (net $/trade)
```

The fade — the taught version — is the exact mirror: **net-negative in all 20
fade cells, and 0 of 4 years positive in 15 of them.** But the honest statistic
tops out at |T| = 2.45 against a 3.28 family ceiling, so this is *suggestive*,
not established, in either direction. §41.5 gives the reasons to discount it
further.

The direction rule is doing real work rather than riding index drift:
replacing it with always-long on the identical bars gives -$2.45, -$0.20,
-$1.71 and +$3.13 (Judas-15 h24, Judas-60 h24, ORB-30 h24, ORB-60 h12) against
+$11.90, +$11.53, +$10.21 and +$5.93 for the same four cells. So this is not
research/28-search-exhausted.md §28.4's "direction anchor carries no information" failure.

## 41.4 There is no significantly-negative strategy here

The task asked for reliable losers, on the theory that their inverse may win.
**There are none.** On the corrected statistic the most negative cell in the
family is T = -3.23 (the mirror of the 13:00 FVG cell above, 2/4 years), and
the most negative *ICT-taught* direction is the Judas fade at T = -2.45. Both
are under the ceiling.

This also revises what research/40-fair-value-gaps.md §40.2 claimed and §40.7 already retracted: FVG
retracement, replicated here, is **T = -2.66 at hold 12**, not t = -7.86. It is
still the most consistently negative thing in either note — negative in all
twelve retracement cells and 0/4 years positive at every hold — but it does not
clear the ceiling, and its per-trade gross t of -3.48 is itself inflated by
firing 12.6 times a session on a 12-bar hold.

Sign-shuffled controls were run on the eight most extreme cells. Reported on
the gross statistic against a zero-centred null (the raw `shuffled_control`
null is centred at -COST/se, so comparing a negative net t to a negative max is
vacuous), only the FVG retracement cells at holds 12 and 24 exceed the 200-rep
maximum (on the per-trade gross t — `shuffled_control` works per trade, not
per session) — and the shuffle randomises each trade's sign independently, which
*destroys* the within-session clustering that inflates those cells. The control
cannot rescue what §41.2 already discounted.

## 41.5 The open-momentum thread — and three reasons it is not a candidate

The one shape worth flagging is that Judas-follow and ORB-follow are
**monotonic in hold** and 4/4 years positive at the long end — the property
that made research/40-fair-value-gaps.md §40.3 take FVG continuation seriously.

```
JUDAS 60min FOLLOW hold 24   n=1,031   gross +$14.75/session   T = +2.45
   net +$11.53/trade   2021 +$2.45  2022 +$12.08  2023 +$9.30  2024 +$22.24
   always-long on the same bars: -$0.20 (t=-0.03)
```

Three reasons it stays in a drawer:

1. **It fails research/18-mass-search-results.md's trim test.** research/18-mass-search-results.md rejected the range/breakout
   family on two counts: 69% of its profit sat in 5 trades, and its t
   collapsed to 1.64 when 10 trades were trimmed. The trim-10 count is the
   directly comparable one, and it is the load-bearing result here:

   ```
                        drop 10 biggest wins    top 5 trades   top 5% of trades
   JUDAS 60min FOLLOW h24  t 1.91 -> 0.91 ($5.22)     30%           193%
   ORB   30min FOLLOW h24  t 1.61 -> 0.58 ($3.48)     38%           227%
   JUDAS 15min FOLLOW h24  t 1.62 -> 0.59 ($4.15)     36%           228%
   ORB   60min FOLLOW h12  t 1.39 -> 0.28 ($1.13)     48%           258%
   ```

   Removing ten winners from ~1,030 trades halves or quarters every cell —
   worse than the collapse that got the family rejected in research/18-mass-search-results.md. The
   concentration figures are not directly comparable to research/18-mass-search-results.md's (5 trades
   here is 30-48%, not 69%), but the top-5% shares above 100% mean the rest of
   the distribution is net-negative: the entire result lives in a handful of
   trend days.

2. **This family was already tested and rejected, at a higher t.** research/18-mass-search-results.md
   swept 44 range/breakout variants and found t_beta = **+3.06 with "4/4
   positive years"**; research/20-optional-stopping-ceiling.md §20.7 lists it first in the table of *lucky
   winners that would each read as a discovery if reported alone*. This run
   rediscovers the same mechanism at T = +2.45. The prior should go **down**.

3. **It is under-powered by an order of magnitude.** For this cell to reach the
   4.05 ledger ceiling at n ~ 1,030 it would need roughly $24.50/trade — about
   12 MNQ points. Observed: $11.53, i.e. 5.8 points. The search cannot resolve
   an edge this size (research/20-optional-stopping-ceiling.md's detection-floor argument, restated on this
   cell's own standard error rather than borrowed).

> **H7.** On MNQ RTH 5-minute bars, entering at 10:30 ET in the direction of
> the first 60 minutes of RTH (close of the 10:25 bar vs the 09:30 open) and
> holding 24 bars has positive expectancy net of the measured $3.22 round turn.
>
> **Test.** Data after 2026-09-06 only — everything above is discovery sample.
> **Decision, all five required:** `t_gross_clustered` > 3.0 AND n >= 300
> sessions AND positive in a majority of months AND `t_gross_clustered` still
> above 2.0 after dropping the 10 largest winners AND it beats always-long on
> the identical bars by more than 1.0 t (research/28-search-exhausted.md §28.4).
> **Stop rule:** if n >= 300 is not reached by 2027-06-01, report underpowered.
> **Prior: low.** It fails the trim criterion in-sample, and research/18-mass-search-results.md already
> rejected this family at a higher t. This is registered as a falsification
> target, not a promising lead.
>
> Not deployed. Nothing in the live path changes.

## 41.6 What is and is not established

**Established:**
- **Order blocks, liquidity sweeps and breaker blocks carry no measurable
  directional information** on MNQ 5-minute RTH bars in either direction.
  88 cells, max |t_gross_clustered| = **1.29**. These are the three most-taught
  SMC entries and they are statistically inert.
- **10:00-11:00 ET is not directionally special.** Six paired per-session
  difference tests across two structurally different rules: all |t| < 0.7,
  signs inconsistent across holds.
- **The family has no reliable loser, therefore no tradeable inverse.** The 16
  cells that looked significantly negative were commission, not prediction, and
  no cell is below the -$6.44 gross inversion threshold.

**Not established, and explicitly not claimed:**
- That the Judas / Power-of-3 fade loses money significantly. It loses in all
  20 cells and 0/4 years in 15 of them, but the cells are nested (they share
  ~1,030 trades) so "20/20" is not a p-value, and the best |T| is 2.45.
- That open-direction-follow wins. T = +2.45, below both ceilings, fails the
  trim criterion, and its family was rejected once already at a higher t.
- Anything about ICT concepts this data cannot reach: premarket / Asia-session
  ranges (the *actual* referent of the Judas swing), higher-timeframe draw on
  liquidity, or order-flow "inducement". RTH-only 5-minute bars cannot test
  those, and the negative results above do not generalise to them.

**Method worth carrying forward.** Running every configuration in both
directions makes the pooled gross mean identically zero, so pooling is
uninformative — but it makes the family *maximum* directly comparable to the
analytic ceiling, and it makes cost-driven pseudo-findings obvious: a real edge
cannot look significant in both directions at once. Combined with per-session
gross scoring it costs 2x the trials and would have caught the §40.2 error on
its own.

## 41.7 Trial ledger

```
this session          216   (100 configs x 2 dirs = 200 new, plus 16 FVG
                             calibration cells that RE-RUN research/40-fair-value-gaps.md rather
                             than adding trials)
new trials added      200
project ledger before ~3,464  (research/28-search-exhausted.md's ~3,440 + research/40-fair-value-gaps.md's 24)
project ledger now    ~3,664  ->  ceiling t = 4.06
```
