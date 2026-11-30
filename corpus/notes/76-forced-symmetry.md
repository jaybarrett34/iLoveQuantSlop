# 76. The account was forcing 1:1 on every trade

2026-09-08 ~07:20 MST. Found while diagnosing why the one-shot was rejected
(research/75-the-rejection.md). The rejection message named Topstep's **Position Brackets**
feature; reading the order history to decode it produced a finding about the
user's own trading instead.

## 76.1 Ten entries, ten times 1:1

Every market entry on this account is accompanied by a stop (type 4) and a
limit (type 1) created at the same timestamp — the platform auto-brackets.
Fourteen days of history:

```
           timestamp lots  stop dist  targ dist    R:R
 2026-09-04T03:53:37    3       4.50       4.50   1.00
 2026-09-04T06:08:01    1      30.00      30.00   1.00
 2026-09-04T07:25:05    3      30.00      30.00   1.00
 2026-09-04T07:43:08    3      23.62      23.62   1.00
 2026-09-04T08:09:38    3      30.00      30.00   1.00
                              ... 10 of 10 ...
  median realised R:R: 1.00
```

**The distance varies — 4.50, 23.62, 30.00 — but the symmetry never does.**
Whatever width was set, stop and target were always equal.

On 2026-09-06 the user asked me to "check my last few trades to get a look at
my 2:1 prayer OCO bounds", and I discussed those trades in those terms without
ever checking the order records. **The account was running 1:1 on every one of
them.** A 2:1 bracket was not achievable through that mechanism at all.

## 76.2 What the forced symmetry cost

research/58-brackets-resolved.md's explore table, same stop width, ratio varied:

```
  $40 stop / $80 target  (2:1)   18.2% ruin
  $40 stop / $40 target  (1:1)   42.5% ruin
```

**At a fixed stop, 1:1 more than doubles ruin against 2:1.** The trades above
ran 3 lots at 30 points, which is $180 of risk per trade against a $2,000
MLL — eleven losers to a dead account — at the ratio that roughly doubles the
chance of getting there.

It also explains a thing the user described directly: 1:1 produces a win rate
near 50%, which feels acceptable while being the worse configuration.
research/58-brackets-resolved.md §58.2 called this the win-rate trap and measured it at 49.7% wins
with 50.6% ruin. That was a simulation. This was the account.

## 76.3 Two corrections to earlier work

**research/54-not-losing.md §54.7 and research/58-brackets-resolved.md both said brackets should push ruin lower and
that "the instinct to bracket is right".** That stands, but it assumed the
bracket was the one the trader chose. Here the platform substituted its own,
symmetric, and the substitution reversed the benefit.

**I analysed these trades on 2026-09-06 and accepted the stated 2:1 without
verification.** The order history was one API call away the entire time. The
error is the same class as research/75-the-rejection.md's: I reasoned about a system's behaviour
from what it was described as doing rather than from what it recorded doing.

## 76.4 What to do about it

Enabling **Auto OCO Brackets** — the same setting that unblocks the one-shot —
is what allows order-level brackets with independent stop and target
distances. Until then every trade on this account is 1:1 regardless of intent,
and the measured optimum ($120 stop / $240 target, research/58-brackets-resolved.md) cannot be
expressed.

That makes the setting worth changing independent of whether the one-shot is
ever taken.

## 76.5 The realised ratio is 0.58, not 1.00 — and it explains the whole loss

The order records show brackets SET at 1:1. The realised fills show something
worse. 135 closed trades over 21 days:

```
  win rate            52.6%
  average WIN         $+21.39
  average LOSS        $-36.94
  ratio |win/loss|     0.58        <- 1.00 would be symmetric
  total net           -$845.42
  expectancy/trade     -$6.26
```

That -$845.42 is, to the cent, the account's entire drawdown from $<REDACTED>.
This window is the whole story.

### Three ratios, each worse than the last

```
  intended by the trader        2.00 : 1
  enforced by the platform      1.00 : 1     (research/76-forced-symmetry.md §76.1)
  actually realised             0.58 : 1
```

The platform halved the intended ratio. Something else then halved it again.
The gap between 1.00 set and 0.58 realised can only come from trades that did
NOT resolve at their brackets — manual closes. Winners taken before the target,
losers held past the stop or averaged. That is the disposition effect, and
here it is measured on real money rather than cited.

### The win rate is not the problem

```
  breakeven win rate at 0.58:1     63.3%
  achieved win rate                52.6%
```

**The trader wins more often than not and still loses**, because the losses
are 73% larger than the wins. Decomposed at the realised numbers:

```
  0.526 x $21.39  -  0.474 x $36.94  =  -$6.26/trade   (matches exactly)
```

At a symmetric 1:1 with the same 52.6% win rate the expectancy would have been
positive before costs. **The entire loss is the size asymmetry, not the
direction calls.** The eye was fine. The exits were not.

### Why this is the most actionable finding in the project

Everything else measured tonight is worth 1-5 percentage points of ruin. This
is worth the whole account. And unlike an edge, it is not something that has
to be found in the market — it is a mechanical consequence of letting losers
run past a stop that was already set correctly.

Two fixes, both concrete:
- **Enable Auto OCO Brackets** so the intended 2:1 can actually be expressed
  (§76.4). At 2:1 the breakeven win rate falls to 33%, against 52.6% achieved.
- **Do not close manually.** The brackets were already better than the
  discretion applied on top of them. The 1.00 -> 0.58 step is entirely
  self-inflicted.

## 76.6 RETRACTION of §76.5 — I made the research/46-the-cost-artifact.md error on live data

§76.5 concluded "the entire loss is the size asymmetry, not the direction
calls. The eye was fine. The exits were not," and recommended the user stop
closing manually. **That is wrong.** Splitting the same 135 closes by how they
exited:

```
  exits via BRACKET (stop/limit)   n=  5   0.0% win   avg -$72.80   total -$364
  closed manually (market)         n=130  59.2% win   avg W +$22.95
                                                      avg L -$33.55   total -$10
```

**The manual trading was approximately breakeven gross: -$10 over 130 trades.**
Only five exits ever reached a bracket, and those five account for -$364.

Clean decomposition, matching the account to the cent:

```
  gross P&L on 135 closes        $  -374.50      44%
  fees+commissions on 270 fills  $  -470.92      56%
                                 -----------
  net                            $  -845.42
  account drawdown from $<REDACTED>  $  -845.42
```

**The single largest component of the loss is FEES, at 56%.** Then five
stop-outs. The discretionary trading contributes about 1%.

### How I got it wrong

§76.5 computed win/loss ratios on P&L **net of a fixed per-trade fee**. That
mechanically shrinks every win and enlarges every loss:

```
  gross  avg win $22.95   avg loss $33.55   ratio 0.68
  net    avg win $21.39   avg loss $36.94   ratio 0.58
```

The 0.58 I reported was partly the fee, not the market. **This is precisely
research/46-the-cost-artifact.md §46.1 — significance and ratios computed on net P&L measure the
commission rather than the trader — and I made it on live data twelve hours
after writing dsr_gate.py to prevent exactly this class of error.**

The forced 1:1 symmetry (§76.1) is still real, and still worth fixing. It is
simply not what caused this drawdown, because almost nothing resolved at a
bracket.

### What the numbers actually say

270 fills in 21 days is roughly **13 fills a day, about 6.5 round turns**, at
$1.74 per fill. That is ~$23/day in fees against a $<REDACTED> account, and it is
56% of everything lost.

This is research/66-trade-management.md §66.6 — *expected loss is trade count times cost, and almost
every technique is a trade-count instrument* — confirmed on a real account
rather than in simulation. The correct advice is not "stop closing manually".
It is **trade less often**, which is the same conclusion the whole project
keeps arriving at from every direction.

The recommendation in §76.5 is withdrawn.
