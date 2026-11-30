# 40. Fair Value Gaps — the popular version is backwards

2026-09-06. Asked to look at "guru elements" — gamma, FVG. FVG is a precise
three-bar rule, so it is testable; gamma is not, with the data we have.

## 40.1 What was tested

Bullish FVG: bar 1's high below bar 3's low, leaving an untraded gap across
bar 2. Bearish is the mirror. Two opposite claims, tested separately:

  CONTINUATION  the gap marks displacement — trade WITH it
  RETRACEMENT   price returns to fill the gap — trade AGAINST it

1,032 sessions, 79,293 RTH 5-minute bars. Costs are the measured $3.22 round
turn (research/32-exit-slippage-was-never-measured.md), not an assumption.

## 40.2 The retracement version is reliably WRONG

```
RETRACEMENT   gap>=0  hold  3   n=14,739  mean -$4.94  t=-7.86
              gap>=0  hold 24   n=10,609  mean -$8.54  t=-4.79
              gap>=10 hold 24   n= 4,056  mean -$11.60 t=-3.50
```

Negative in **all twelve configurations**, t from -2.61 to -7.86. This is the
version most commonly taught — "price comes back to fill the gap" — and
trading it loses money consistently and significantly. That is a real finding
in its own right, and the strongest signal in the table.

## 40.3 Continuation is weakly positive, and MONOTONIC

```
              hold=3   hold=6   hold=12   hold=24
gap  0.0      -1.50    -1.52     +0.93     +2.10
gap  5.0      -1.24    -1.08     +1.16     +4.36
gap 10.0      -1.50    -1.97     +0.91     +5.16
```

Bigger gap is better; longer hold is better; monotonic in both dimensions.

**This is the property the volume rule lacked.** research/36-volume-decomposed-and-the-news-filter.md §36.2 found the
volume effect existed only in the 1.5-2.0 band and vanished above it, and
that non-monotonicity was the clearest evidence it was fitted. Here the
gradient runs the right way in both directions, which is what a real
mechanism looks like.

Stability by year, best cell (gap>=5, hold 24):

```
2021  n=1,504  mean -$0.18  t=-0.04
2022  n=1,903  mean +$8.67  t=+1.55
2023  n=1,542  mean +$1.72  t=+0.43
2024  n=1,581  mean +$6.06  t=+1.26
ALL   n=6,530  mean +$4.36  t=+1.79
```

Positive in 3 of 4 years, no single year carrying it.

## 40.4 It is NOT established

Best cell t=+1.79 against a noise ceiling of 2.52 for the 24 trials in this
sweep alone — and that ignores the ~3,440 already spent (research/28-search-exhausted.md). Every
individual year is under t=1.6. Pooled mean across all 24 cells is
**-$3.22/trade, exactly the cost**, meaning gross edge across the family is
zero and only the continuation corner is positive.

> **H6.** On MNQ RTH 5-minute bars, entering in the direction of a Fair Value
> Gap of >=5 points and holding 24 bars has positive expectancy net of the
> measured $3.22 round turn.
>
> **Test.** Data after 2026-09-06 only — everything above is the discovery
> sample. **Decision:** t > 3.0 AND n >= 500 AND positive in a majority of
> months AND it survives a sign-shuffled control.
> **Stop rule:** if n >= 500 is not reached by 2027-03-01, report underpowered.
>
> Not deployed. Nothing in the live path changes.

## 40.5 Gamma — cannot be tested here

Dealer gamma positioning is real market structure, but measuring it needs NQ
options open interest by strike, which ProjectX does not carry. It would
require a separate feed (CBOE or paid). Not testable with what we have, and
not worth asserting without data.

## 40.6 Account state, and why nothing gets deployed

```
Combine  $<REDACTED>   floor $<REDACTED>   ->  $154.58 of room = 77 points at 1 lot
Toy      -$199.14
```

**The Combine has 77 points of room.** MNQ covers that in a normal ten
minutes. Any strategy run there is a coin flip on the account's life, not an
experiment — the sample would end before it could mean anything. It should be
left alone.

The toy account is the correct vehicle for anything live: real fills, real
costs, no consequence but time.


---

## 40.7 ❌ CORRECTION — §40.2 overstated, and the headline was cost

2026-09-06, same day. The classic-indicator sweep exposed a methodology error
in this note, and it retracts its strongest claim.

§40.2 reported FVG-RETRACEMENT as "reliably WRONG", t = -7.86, and I described
it to the user as the most statistically solid result in the project. **That
t was measuring the transaction cost, not the market.**

Scored correctly — GROSS P&L, one observation per SESSION rather than per
trade:

```
                 gross/session   net/session   t_gross_clustered
continuation        +$17.00        -$10.59          +1.96
retracement         -$17.00        -$44.59          -1.96
```

The two are exact mirrors, as they must be. **Gross t is ±1.96, not -7.86**,
and neither clears any reasonable ceiling.

### The two errors, both mine

1. **Significance on NET.** With ~9 signals per session at $3.22 each, the
   cost term is large, constant and perfectly reliable — so a t-test on net
   P&L detects the commission with enormous confidence and says nothing about
   predictability. Any frequent rule will look "significantly negative" on
   net.
2. **Per-trade, not per-session.** Trades within a session overlap and share
   a regime. Treating each as independent inflated t by 2-3x.

### The consequence for "popular losers"

The idea that a reliably-losing strategy is a tradeable inverse mostly does
not survive contact with costs. **Inverting pays the round turn twice**: the
inverse of a rule earning `m` earns `-m - 2 x $3.22 = -m - $6.44`. So a rule
must lose more than $6.44/trade GROSS before flipping it is worth anything.
Across 92 classic-indicator cells the best inverse reached t=+1.73. None
qualified.

### What survives from this note

The §40.3 continuation gradient is unaffected in shape — it is monotonic in
gap size and hold length, positive in 3 of 4 years, and at hold 24 it is
gross +$48.80/session, net +$28.07, clustered gross t = +2.37. Still under
the ceiling, still not established, but it is the honest version and it is
better than the number this note originally led with.

H6 stands unchanged, and now has the correct scoring attached to it.


---

## 40.8 H6 AMENDED — the gradient is the claim, not a cell

2026-09-06, after the long-horizon sweep. It found FVG continuation is
stronger at longer holds:

```
hold   gross/session   net/session   t_gross
  12       +$33.53        +$8.88      +2.11
  24       +$48.80       +$28.07      +2.37
  60       +$54.78       +$46.28      +2.49
```

Monotone in hold, and separately monotone in gap threshold (§40.3). At hold
60: 2,337 trades over 886 sessions, positive net AND positive information
coefficient in **all four years**, and net +$17.55/trade — economically
substantial. Still t_gross = 2.49 against a 3.01 ceiling.

**A proposed H6b (hold 60, morning entry) is DECLINED.** Registering it would
spend a second trial against the future-data stream on a hold that was chosen
by looking at explore data — exactly the fitted-parameter move this project
keeps catching. Instead:

> **H6 (amended).** The FVG continuation effect is REAL and its net edge
> increases monotonically with hold length.
>
> **Test.** On data after 2026-09-06 only, run gap>=5 at holds 12, 24 and 60
> with the entry window capped identically for all three (bar <= 16, so
> "longer hold" cannot become "morning entry" — research/48-long-horizon.md §48.7).
> **Decision:** net edge/trade must be positive AND monotone increasing
> across all three holds, AND t_gross > 3.0 at hold 60, AND n >= 500 trades.
> **Stop rule:** underpowered if n < 500 by 2027-06-01.

This is a **stronger** prediction than any single cell — a three-point
gradient in a pre-specified direction is far harder to satisfy by chance than
one threshold — while costing exactly one trial instead of two.

### Two caveats that must travel with it

- **2022 carries it.** IC 0.099 in 2022 against 0.030 in 2021. The effect is
  positive in all four years, which H7 cannot claim, but it is not evenly
  distributed.
- **It runs ~2.6 concurrent positions** at hold 60. The +$46/session is
  earned on 2.6 contracts, not one, so per-contract economics and margin are
  worse than the headline. Any deployment must size for that.


---

## 40.9 ❌ SUPERSEDED — H6 did not replicate cross-instrument

2026-09-07. See **research/52-fvg-cross-instrument.md**. Databento history for MES / MYM / M2K made the
research/36-volume-decomposed-and-the-news-filter.md §36.1 test available for this rule, and it is the test that matters.

```
gap >= $10/contract, entry bar <= 16, identical 1,289-session window
        net $/trade  h12    h24    h60      t_gross h60    verdict
MNQ                 +1.71  +2.05  +9.14        +1.77       PASS
MES                 -1.98  -4.30  -1.70        +0.91       FAIL
MYM                 -2.34  -1.97  +0.40        +0.89       FAIL
M2K                 -2.36  -3.25  -2.88        +0.11       FAIL
```

The monotone-in-hold claim of §40.8 replicates on **1 of 4** instruments — the
one it was found on. Ten of twelve focal cells sit inside a permutation null.
Pooled over the three unseen instruments, t = +1.14 at hold 60.

The §40.8 caveat that "2022 carries it" is now much worse than a caveat:
per-year IC is uncorrelated across the four instruments (**mean pairwise
-0.009**), and each has a different best year. MYM's 2022 is its *worst*.

MNQ's own headline weakened too, and part of the old number was an accounting
artifact: `mnq_5m_continuous.json` is ratio back-adjusted and inflates explore
P&L by ~13.5% (research/46-the-cost-artifact.md §46.7). On actual traded prices with a dollar-constant
threshold the 2021-2024 figure is +$12.82/trade at t_gross +2.16 (published:
+$17.55 / +2.49), and adding 2025 — never searched for this rule, and negative
in it — takes it to +$9.14 / **+1.77**.

H6 stands as a registered claim and `fvg_shadow.py` keeps logging, but it is
**downgraded**, its decision rule should be amended to require the
cross-instrument condition, and confidence is now ~15-20%. Nothing deploys.
