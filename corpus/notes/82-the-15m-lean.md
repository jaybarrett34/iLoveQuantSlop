# 82. Looking for a "least bad" direction on 15-minute bars

2026-09-08 ~19:40 CT. User asked for a generalized directional lean at 15m —
not an edge, explicitly "least fucky". `lean_lab.py`, ten pre-specified rules,
holds of 1/2/4 bars, 25,948 explore 15-minute bars.

## 82.1 Two rules passed the in-sample bar

At a 4-bar (60-minute) hold:

```
rule                          n      $/trade      t   shuf p    net$
1. follow previous bar     20,958      +2.39   +3.09   0.001   -0.83  PASS
4. breakout 4-bar high/low  4,703      +5.43   +3.42   0.000   +2.21  PASS
```

Rule 4 is the first thing in this project to clear `t > 3.0` **and** show
positive net P&L after the $3.22 round turn. So it got the full autopsy.

## 82.2 The autopsy

```
per-trade gross        t = +3.42   net +$2.21/trade
non-overlapping        t = +3.04   overlap inflation only 1.13x
per-session gross      t = +2.57   (research/46-the-cost-artifact.md standard)
per-session NET        t = +1.05   <- the cost
DSR at 13,824 trials   0.0013      vs 0.95 required
```

Overlap was NOT the problem — 1.13x, unusually clean. Aggregation to sessions
and the cost did the damage, and the trial-count bar finished it.

## 82.3 The out-of-sample test, which is the one that matters

```
                          sessions      n    gross      t     net    95% CI
EXPLORE (fitted here)          998  2,689   +$6.09  +3.04  +$2.87  +2.16..+10.03
VALIDATE 2025 (unseen)         247    641   -$1.52  -0.20  -$4.74 -16.36..+13.33
```

**The sign flipped.** Validate's interval is wide enough to contain the explore
estimate, so this does not *disprove* the tilt — it gives it no support, which
is the same practical answer. Sealed 2026 untouched.

## 82.4 The drift, and a hypothesis it generated

`ALWAYS LONG` is the only thing whose *hit rate* replicates:

```
                   15m P(up)   60m P(up)   60m $/trade
EXPLORE <=2024        51.8%       53.1%        +$1.18
VALIDATE 2025         51.1%       52.6%        -$0.02
```

P(up) > 50% in both tranches at both horizons, but the dollars do not follow —
equity indices fall faster than they rise, so a higher win rate buys nothing
in raw returns.

**That suggested a real hypothesis: a bracket truncates the left tail, so the
higher win rate should become usable when the loss is capped.** Tested
bracketed LONG against bracketed SHORT, same barriers:

```
$40/$120 3:1   EXPLORE  LONG -$2.17  SHORT -$4.35   L-S +$2.18
               VALIDATE LONG -$3.45  SHORT -$2.79   L-S -$0.67
$40/$80  2:1   EXPLORE  L-S +$1.57   VALIDATE L-S +$0.14
$60/$60  1:1   EXPLORE  L-S +$2.09   VALIDATE L-S -$1.62
```

Explore showed long beating short by ~$2/trade at every geometry. **None of it
survived 2025.** Every configuration loses money on both tranches regardless of
side. Hypothesis generated from the data, tested properly, dead in four
minutes — which is the correct speed for a dead hypothesis.

## 82.5 Where this leaves direction

Nothing tested at 15 minutes produces a directional lean that survives out of
sample. `oco.py --lean` implements the breakout tilt and labels it as not
established; on this evidence it should not be used, and the flag stays only
because the label is more useful than the absence.

What does survive, and is what the module actually sells: **bounds** (daily
range OOS R2 0.231, research/81-yesterday-tells-you-one-thing.md), **geometry** (ratio and size, research/79-the-session-boundary.md), and
**trade count** (research/77-your-actual-edge.md). Direction remains a coin, and after 13,868 trials
that is a measurement, not a shrug.
