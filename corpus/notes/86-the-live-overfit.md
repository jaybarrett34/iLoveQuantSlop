# 86. Overfitting, measured live, in real time

2026-09-08 ~21:15 CT. The user asked for tick-scale ML and said explicitly
"overfitting is preferred". `tape.py` obliges — a gradient-boosted classifier
refit every 5 rows on a rolling 900-row window of 1-second book features,
predicting the sign of the mid ~11 seconds ahead. It also grades itself, which
is the only part that matters.

## 86.1 The number

```
  IN-SAMPLE accuracy      1.000
  LIVE FORWARD accuracy   0.491    n = 658    base rate 0.514
  overfit gap            +0.509
```

**The model memorised 900 rows perfectly and forecast nothing.** Every one of
those 658 predictions was made before the outcome existed and graded ~11
seconds later against what the market actually did.

## 86.2 What 658 predictions can and cannot say

```
  95% CI on accuracy          [0.453, 0.529]
  vs a coin (0.500)           z = -0.46   p = 0.644
  vs the base rate (0.514)    z = -1.18   p = 0.238

  smallest edge detectable at 80% power:  5.5 pp over 50%
  smallest edge detectable at 95% power:  7.0 pp over 50%
```

Honest statement: **this rules out a large edge and cannot rule out a small
one.** 49.1% is not significantly below a coin, and not significantly below the
base rate either. What it establishes is that nothing bigger than ~5.5
percentage points is present.

That bound is enough for the decision. The fee is 2.44 ticks per contract
round turn (research/80-the-tick-scale-surge.md) against barriers 5-20 ticks wide, so a 3-point accuracy
edge — which this sample could not detect — would still lose money. **The
undetectable region is entirely inside the unprofitable region**, which is the
useful way to state a null of this kind.

## 86.3 Why this matters more than the backtests

`results/ml_ceiling.json` found in-sample AUC 0.98 against out-of-sample 0.50
on 41,109 five-minute bars. That was a backtest, and backtests can be wrong
about their own splits in ways that are hard to see.

**This reproduced the same result live, at one-second resolution, on today's
tape, in about four minutes of wall clock.** No split to get wrong: the
prediction is written to a log before the bar exists, and settled against the
real mid. It is the cleanest demonstration in the project that in-sample fit
carries no information about out-of-sample performance, and it cost nothing to
produce because the model was going to be built anyway.

The design worth keeping is not the model. It is that **the readout prints the
in-sample and the live-forward number side by side.** A model that only shows
you 1.000 is indistinguishable from a good one until money is on it.

## 86.4 Standing

`tape.py` stays as a monitoring readout for book state — spread, imbalance,
OFI, realised vol, all in ticks — which is genuinely useful. Its lean is not
tradeable and the module says so on every refresh. Registered as FAIL.
