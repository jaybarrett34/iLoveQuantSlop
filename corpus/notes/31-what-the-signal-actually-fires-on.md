# 31. What the signal actually fires on — it is not the open, it is the close

Prompted 2026-08-28 by the question: *are you just looking for an open?*

Fair question, because that is exactly what the rule used to be doing. The
clock artifact (research/22-adversarial-adjudication.md) had the trailing 12-bar window crossing the
overnight gap, so the filter fired on 96.7% of days at 09:30 — it was
detecting **the session open**, not unusual volume. The fix was the
same-session guard in `qualifies`.

## 31.1 The open artifact is gone — verified, not assumed

Explore tranche, 1,032 sessions, 79,293 bars:

```
signals on the session's FIRST bar        0
share of signals at 09:30 or 09:35 ET     0.0%
```

Zero, both ways. That artifact is dead.

## 31.2 But the raw signal is now dominated by the CLOSE

The mirror image, which I had not looked at:

| time (ET) | signals | share |
|---|---|---|
| 15:55 | 690 | 13.5% |
| 15:50 | 584 | 11.4% |
| 14:00 | 199 | 3.9% |
| 15:00 | 174 | 3.4% |

**A quarter of all raw signals are in the last two bars of the day.** That is
the closing auction and MOC imbalance driving a genuine volume spike. As a
volume detector it is working correctly; as an *alpha* signal it would be
detecting the clock again, just at the other end of the session.

## 31.3 Why that does not contaminate the result

None of them are tradeable, and none of them were ever scored. A 15:50 signal
needs 12 bars of hold and the session has 2 left, so:

- the **backtest** never scored them — no forward window exists in the data;
- the **live bot** never enters them — `hold_completes_in_session` vetoes any
  entry whose hold would run past 16:00 ET.

Two independently written rules that happen to draw the same line. Measured:
of 2,759 signals that have a full hold available, **100.0%** fall inside the
live-reachable entry window (09:30–14:55 ET) and **0** are vetoed as too
late. The backtest population and the live-tradeable population are the same
set. That is the thing worth checking, and it checks out.

## 31.4 What it does fire on: the afternoon

Tradeable signals only, explore tranche, net of the $1.22 round turn:

```
ALL                n=2759   mean $+7.01/trade   t=+2.18   win 50.2%

hour ET      n    mean $      t
10:00       69    +31.58   +1.81
11:00      211     -1.45   -0.17
12:00      447     +9.39   +1.64
13:00      818     +8.33   +1.94
14:00     1214     +5.32   +0.87
```

Two honest observations:

1. **The rule is not "unusual volume"; in practice it is "afternoon volume
   expansion."** 74% of tradeable entries are after 13:00 ET. That is a much
   narrower claim than the spec's wording suggests, and it caps the daily
   opportunity count.
2. **No single bucket carries the result.** Positive in four of five hours,
   and the largest per-trade number (10:00) is the thinnest bucket at n=69,
   which is exactly where not to look. The bulk sits in 13:00 at t=+1.94.
   Nothing here survives multiple testing on its own.

The 50.2% win rate with a +$7.01 mean says this is a small skew effect, not a
hit-rate effect — the winners are slightly larger than the losers, and that
is the whole of it.

## 31.5 Standing conclusion — unchanged

t=+2.18 across 2,759 trades, drawn from a search of ~3,440 trials, is below
the noise ceiling for a maximum-t statistic over that many trials
(research/28-search-exhausted.md). **This is still not an established edge**, and nothing in this
note changes that. What the note does establish is narrower and worth having:
the signal is no longer a disguised clock reading, and the population the
backtest scored is the population the live bot can actually trade.
