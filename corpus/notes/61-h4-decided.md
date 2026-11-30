# 61. H4 decided — FAIL, and the inversion holds a third time

2026-09-08 ~02:00 CT. **H4 FAILS its pre-registered rule.**

```
REGISTERED   volatility-scaled sizing raises P(pass) vs flat size at equal
             mean edge
RULE         >=5pp improvement in P(pass) in a full payout-chain simulation,
             surviving the zero-edge control

 avg lots     flat   vol-scaled    delta   verdict
      2.0    19.0%       17.7%    -0.0pp     fail
      3.0    21.8%       21.4%    -0.0pp     fail
      4.0    21.0%       21.0%    +0.0pp     fail

best improvement +0.0pp against +5.0pp required  ->  FAIL
```

Vol-scaling is not merely short of the bar; at two of three sizes it is
slightly **worse** than flat. Recorded as failed, not retried with adjusted
parameters.

## 61.1 Why this is not a contradiction of research/58-brackets-resolved.md

research/58-brackets-resolved.md s58.5 measured the same sizing rule cutting ruin from 31.2% to 26.7%.
Both results are correct and they are the same fact seen from two ends.

**Volatility-scaled sizing is a variance reducer.** That is its whole
mechanism: research/36-volume-decomposed-and-the-news-filter.md found mean P&L flat across volatility terciles while
standard deviation moves ~50%, so sizing down into high volatility gives up
nothing in the mean and removes the tail.

Removing the tail is exactly what you want when the tail can kill you, and
exactly what you do **not** want when the tail is the only thing that can
carry you to a target the drift never will.

```
objective                        variance is...      vol-scaling
minimise ruin (research/58-brackets-resolved.md)         the enemy           HELPS  -4.5pp ruin
maximise P(pass) (here)          the engine          does nothing
```

## 61.2 The inversion, now confirmed three independent ways

```
research/54-not-losing.md s54.6   bold_vs_timid: negative edge, best risk $400 for P(pass),
                 $100 for survival. Opposite optima.
research/59-what-an-attempt-is-worth.md         P(pass) peaks at 3 lots; 48% of ONE-lot attempts fail by
                 EXPIRING rather than losing -- too timid to arrive.
research/61-h4-decided.md (here)  a pure variance reducer helps survival and not passing.
```

Three different constructions, three different datasets, one answer. This is
Dubins-Savage showing up in the data rather than in a citation: **bold play
for a subfair game with a goal, timid play to preserve what you have, and no
sizing serves both.**

## 61.3 What makes this a fair test

Two controls, both of which have killed results in this project before:

**Equal exposure.** Both arms are calibrated by binary search to the same
realised average contract count -- 2.00 vs 2.00 at the 2.0 target. research/54-not-losing.md
s54.8's clock result "won" by 40% until this was enforced, at which point it
was worth nothing.

**Zero directional edge throughout.** If vol-scaling had "helped" here it
could not have been by picking better trades; it has no information about
direction. That control is what makes the null interpretable rather than just
absent.

## 61.4 Registry

Fifth hypothesis decided. **H1 PASS (a risk filter, not tradeable), H4 FAIL,
H5 FAIL, H8 FAIL, H9 FAIL.** One pass in five, and the pass is not a trade.

The surviving positive recommendation is unchanged and is now more precisely
bounded than before: **vol-scaled sizing is worth ~4.5pp of ruin and 0pp of
P(pass).** Use it if the objective is to survive. Do not use it if the
objective is to pass.
