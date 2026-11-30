# 38. Studying the losses — a good idea that reversed on the objective

2026-09-01. Two corrections from the user, both landed.

## 38.1 First correction: I over-read the cross-section

I filed research/37-the-cross-section-says-no.md as "the rule does not work". That threw away information.
Simulated null for a pooled t over n=5,301, 2,000 draws:

```
95% of null pools fall in [-2.04, +1.84]
observed stock pool:            -2.51      OUTSIDE
P(|t| >= 2.51 | null):           0.014
```

The stock result is **not** an absence of signal. It is a consistent NEGATIVE
signal, significant at the 1.4% level. Different claim, and a stronger one.

Failure to generalise also does not by itself convict the MNQ result. Real
effects can be instrument-specific; MNQ has microstructure other index micros
do not. The four lines in research/37-the-cross-section-says-no.md §37.4 still point one way, and I stand by
the conclusion — but "all data is noise" was an over-correction and the
cross-section deserved to be reported as the finding it is.

## 38.2 Second correction: study the losses

Better framing than mine, and in a drawdown-constrained game arguably the
right objective. Characterising the worst decile of MNQ trades against the
rest and the best decile:

```
feature        worst 10%     rest    best 10%   t(worst vs rest)
ratio               2.33     2.00       2.39        3.68
bar_range          65.86    42.11      66.63        8.45
trail_range        31.59    22.61      32.41       10.39
rel_range           2.18     1.89       2.20        2.72
```

**Every feature predicting the worst losses predicts the best gains just as
strongly.** Entry volatility drives magnitude, not sign — §36.2 confirmed
from the loss side. Any filter on these amputates both tails.

## 38.3 Except one, and it looked excellent

```
filter                      n     mean$     t    worst10%  avg loss
ALL (no filter)         2,759      7.01  2.18       -285      -102
quiet tape (trail<25)   1,836      7.75  2.80       -181       -72
```

Keeps 66% of trades, cuts the worst decile 36%, cuts the average loss 29%,
and *raises* both mean and t. The discarded trades carried variance without
carrying edge. Exactly what research/03-modeling-approaches.md §3.2 prescribes: gate on volatility,
do not direct on it.

## 38.4 And then it reversed on the objective

```
variant                  trades/day   mean $   P(pass)
ALL signals                    2.67     7.01     44.9%
quiet tape only                1.78     7.75     29.6%
quiet tape, ZERO edge          1.78     0.00     11.4%
```

**Better on every per-trade statistic, catastrophic on the actual goal.**

The 90-day deadline is why. Cutting 2.67 trades/day to 1.78 removes a third
of the attempts to reach $2,000 before expiry. **Trade frequency is a
resource in this game, and the clock binds harder than the drawdown.**
Variance reduction is free in an unconstrained setting and expensive against
a fixed horizon.

**This is the fifth objective-function reversal in this project** (research/24-consistency-inverts-sizing.md
listed three; the overlay work was the fourth). It is now unambiguously the
largest single source of error here — larger than any modelling choice, any
data bug, any statistical subtlety. Every one of the five looked correct
until the objective was named precisely.

## 38.5 The resolution this points at, untested

The filter fails because it *skips* trades. The same information could be
applied to **size** instead: keep every signal, take smaller size on a wild
tape and larger on a quiet one. That preserves trade frequency — the thing
the deadline is actually consuming — while still cutting variance.

> **H4.** Volatility-scaled sizing (size inversely proportional to trailing
> range, capped at Topstep's limits) raises P(pass) relative to flat size at
> equal mean edge.
>
> **Test.** `payout_lab`-style full-path simulation, pre-registered before
> looking. **Decision:** a >=5pp improvement in P(pass) that survives the
> zero-edge control — if it "helps" at zero edge it is reading noise.

Not tested yet. Deliberately: research/24-consistency-inverts-sizing.md's fourth reversal came from
simulating a sizing rule against the wrong objective, and H4 needs the
payout-chain model, not the Combine-only one.

## 38.6 Standing conclusion

Unchanged, and now better supported: **no edge established.** What this note
adds is that the losses are not separable from the gains by any feature
tested, and that the one filter which appeared to separate them was an
artifact of measuring the wrong thing.

The live bot is untouched. It is still the instrument for measuring
execution cost — 1 fill of 60 — and that remains the only open question the
account itself can answer.
