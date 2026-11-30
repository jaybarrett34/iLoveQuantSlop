# 33. Do risk overlays help? No. And how much runway is left.

2026-08-28. Question: can we add mathematical limits — a "pull at 2× profit"
rule, stops, targets — to improve the odds? Answered by simulation, not
argument. `overlay_lab.py`.

## 33.1 Method

Trades are bootstrapped from the **empirical** explore-tranche distribution
(n=2,759, mean +$7.01) rather than a fitted win-rate/RR pair, so the actual
skew and fat tails survive into the simulation. Each trade carries its **MAE
and MFE over the real path**, so a stop fires when the path *reached* it —
even on trades that would have finished green.

Every overlay is run twice: on the empirical distribution, and on the same
distribution mean-centred to **exactly zero edge**. The second column is the
control. Any overlay that "helps" at zero edge is a bug, because no stopping
rule can create edge in a fair game.

## 33.2 Results

```
overlay                                  edge +$7   ZERO edge
------------------------------------------------------------
baseline (no overlay)                      44.9%      27.5%
stop for the day at +$250                  44.8%      27.6%
stop for the day at +$500  (2x DLL)        45.2%      27.9%
stop for the day at +$1000                 45.0%      27.6%
per-trade stop loss $100                   34.0%      15.9%
per-trade stop loss $250                   40.8%      21.7%
per-trade take profit $250                 38.0%      18.8%
stop $250 + take $250 (1:1)                27.8%      11.4%
```

**Nothing beats the baseline.** Two distinct findings:

**Daily profit locks are neutral.** +$250, +$500, +$1000 all land within
0.3pp of baseline — noise at n=20,000. This is the optional stopping theorem
doing what it does: stopping early when ahead does not change where you end
up, it only changes how you get there. "Pull at 2× input" is neither good nor
bad. It is nothing.

**Stops and targets actively hurt**, by 4–17pp. Three reasons, all real:
1. The distribution is positively skewed — the mean is carried by a right
   tail that a target amputates. Capping at +$250 removes the trades that
   pay for everything.
2. A stop converts would-be winners into realised losses. That is what the
   MAE check captures and what my first pass missed.
3. Every extra round turn costs $1.22, and the edge per trade is $7.01. More
   exits is more cost against a razor-thin margin.

The zero-edge column confirms these are structural, not artifacts: the same
ordering holds when the edge is exactly zero, and the baseline sits at 27.5%
— consistent with the honest zero-edge estimate of 27–29% against the 33.3%
optional-stopping ceiling.

### The one that actually matters

```
with round-turn slippage of $37.50 (research/32-exit-slippage-was-never-measured.md)
baseline                                    0.8%
stop for the day at +$250                   0.9%
stop for the day at +$500                   0.9%
```

If the first live trade's round-turn slippage is typical, **the pass rate
collapses from 44.9% to 0.8%** and no overlay recovers it. This is the only
number on this page worth acting on. Execution cost, not risk management, is
the binding constraint.

## 33.3 What a limit COULD do that these do not

The overlays above all try to shape P&L, which optional stopping says is
futile. The limits that genuinely bind are the ones that protect against
*rule failure* rather than loss:

- **The consistency ceiling.** Best day must stay ≤50% of total profit or the
  target *rises* to `best_day / 0.50`. A single outsized day silently moves
  the goalposts. A cap that stops trading once the day exceeds 50% of profit
  booked so far is not a P&L rule — it is a rule-compliance rule, and it is
  the one overlay with a real mechanism. Worth modelling separately.
- **A slippage circuit breaker.** Halt when measured round-turn slippage
  exceeds the per-trade edge. This is the research/32-exit-slippage-was-never-measured.md rule and it is the only
  limit that addresses the actual threat.

Neither is implemented. Both are `tbd` per the user.

## 33.4 Runway

Explore tranche, 1,032 sessions:

```
trades/day     mean 2.67   sd 2.13   max 12
days with ZERO tradeable signal   129/1032 = 12.5%
```

Combine purchased 2026-08-27, 90 calendar days, expires **2026-11-25**.

| | |
|---|---|
| sessions remaining | **64** (weekdays; holidays not netted) |
| expected trades remaining | **~171** |
| sessions to reach the 60-fill slippage read | **~22** (≈4.5 weeks) |

So the slippage question — the one that decides whether any of this survives
— gets answered around **late September**, roughly a third of the way through
the account, with ~110 trades still in hand afterwards. That is enough runway
to stop cheaply if the answer is bad, which is the right shape for this.
