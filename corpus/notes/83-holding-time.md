# 83. Holding time is the variable that separates the user's winners

2026-09-08 ~19:45 CT. Measured on the 1.5K account's own fills: 530 fills,
264 paired round turns, 2026-09-03 to 2026-09-08, excluding the `auto_run`
trades placed after 19:30 CT.

## 83.1 The account, again

```
  gross  $+20.50      <- POSITIVE across 264 trades
  fees   $322.08
  net    $-301.58
  median hold 13 SECONDS      mean 122s
```

Direction-picking was net positive. The account is down because it was traded
264 times at a 13-second median hold.

## 83.2 By holding time

```
        hold     n   win%   gross$/t  fee$/t   net$/t   total net
       0-10s   107  43.0%     -0.43     1.22    -1.65    -176.04
      10-30s    82  41.5%     -1.64     1.22    -2.86    -234.54
      30-60s    37  56.8%     +2.09     1.22    +0.87     +32.36
     60-300s    22  54.5%     -1.95     1.22    -3.17     -69.84
   300-1800s    11  27.3%    -12.09     1.22   -13.31    -146.42
      1800s+     5 100.0%    +59.80     1.22   +58.58    +292.90
```

**Every dollar of profit on this account came from five trades held over 30
minutes.** They returned +$292.90 net. The 189 trades held under 30 seconds —
72% of all activity — returned -$410.58.

```
  corr(log hold, gross P&L) = +0.198
  permutation p             =  0.0016   (10,000 draws, n=264)
```

The p-value is on the FULL sample, not the 5-trade tail. The relationship
between how long a position is held and what it returns is not noise here.

The 5-trade group on its own is not a sample (n=5, values +80/+10/+80/+80/+49,
CI +$21 to +$98) and nothing should be built on it alone.

## 83.3 The confound, which is serious

**Winners get held longer.** On discretionary trades the causal arrow can run
either way: holding longer may produce profit, or being right may produce
holding. This correlation cannot separate them, and anyone quoting +0.198 as
"hold longer to make money" is over-reading it.

Two things stop it being worthless:

1. **An independent mechanism predicts the same sign.** research/51-h5-decided.md s51.5 measured
   the round turn at 36% of the average 30-second move and ~5% of a 30-minute
   move, from book data, with no reference to this account. Cost amortisation
   does not care why a trade was held.
2. **`auto_run.py` is a randomised version of the same test.** Its entries are
   coin flips and its holds are set by bracket width, not by whether the trade
   is winning. If the wider-bracket rows outperform the tight ones there, the
   confound is broken. That experiment is running now.

## 83.4 What is actionable tonight

Not "hold winners longer" — that is the confounded reading. The clean one:

**Do not open a trade you intend to close in seconds.** At a 13-second median
hold the fee is the largest term in the trade, and 189 of these trades proved
it at a cost of $410.58. This is the same conclusion as research/77-your-actual-edge.md (frequency),
research/80-the-tick-scale-surge.md (tick scale) and chart 2 (the horizon floor), arrived at from a
fourth direction on live money.

---

# 83.5 RETRACTED, same evening

2026-09-08 ~20:10 CT, roughly 25 minutes after the above was written. The
finding does not survive its own robustness checks and should not be used.

## What killed it

```
  Pearson, pooled per-contract, n=431   corr +0.152   p 0.0031
  SPEARMAN rank (outlier-robust)        rho  -0.023   p 0.6317
  drop the 7 longest holds  (n=424)     corr -0.113   p 0.9920
  drop |P&L| top 5%         (n=409)     corr -0.092   p 0.9656
```

**Spearman says nothing, and dropping seven trades flips the sign.** The
Pearson correlation was measuring seven observations:

```
  >30m trades: +336, +1, +80, +10, +80, +80, +49  = +$636.50
  whole-sample sum                                = +$216.00
  -> the other 424 trades lost -$420.50
```

A single +$336 trade carries most of it. `corr(log hold, P&L)` on a fat-tailed
P&L distribution is an outlier detector, not a relationship test, and I ran the
permutation test on the fragile statistic rather than the robust one. The
permutation p of 0.0016 was honest about the null being tested and useless as
evidence, because permuting labels does not fix a statistic that depends on
seven points.

## What was right in the process, and what was not

Right: testing on a second account. The 25K disagreed (corr -0.033) and that
disagreement is what forced the audit. Right also: finding the size confound —
the 25K traded 1 to 15 lots and `corr(log hold, size)` was -0.212, so raw
dollar P&L was contaminated. Normalising per contract was a real fix.

Wrong: I published s83.1-83.4 on the strength of a Pearson correlation and a
permutation p, having already written in research/81-yesterday-tells-you-one-thing.md s81.2 that "run eight rules,
two come back green" is the standard way to fool yourself. This is the same
error with n=1 rule and 7 influential points. The robustness check that killed
it took ninety seconds and I ran it only because a second account disagreed.

**Standing rule from here: for any P&L relationship, report Spearman alongside
Pearson and a leave-the-tail-out sensitivity, in the same table, before the
conclusion.** research/78-the-visual-guide.md's provenance rule made numbers traceable; this is the
equivalent for statistics.

## What survives

Nothing about holding time. The independent mechanism in research/51-h5-decided.md s51.5 — the
round turn is 36% of a 30-second move and ~5% of a 30-minute move — is still
measured and still true, and still argues against second-scale trades. But it
argues on cost arithmetic, not on any relationship found in these fills.

The `auto_run` randomised test (s83.3) remains the only clean way to settle it
and needs a few hundred trades, not nine.
