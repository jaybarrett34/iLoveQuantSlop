# 57. The one shot — a first-passage problem, solved as one

2026-09-07, ~23:15 CT. User instruction: research to a consensus, then take
the account to green or to bust, tonight.

```
balance $<REDACTED>    floor $<REDACTED>    room $154.58
green   $<REDACTED>    needs +$845.42      ratio 5.47 : 1 against
```

This is not a trading problem. There is no edge — direction is 0-for-4 across
620 hand-specified rules (research/47-the-guru-sweep.md), a capacity-controlled GBM (research/56-machine-learning.md), OFI
(research/51-h5-decided.md) and the cross-section (research/49-cross-sectional.md). It is a **first-passage problem**:
maximise P(touch $<REDACTED> before $<REDACTED>) given no directional skill.

## 57.1 The constraint that reversed the answer

The first analysis walked real paths to whichever barrier came first and gave
**1 lot LONG at 18.6%**, best of eight configurations — small wins because
$3.22 per contract comes out of a FIXED $154.58 cushion, so cost per lot is
the only thing breaking the scale-invariance of P = B/(A+B) = 15.5%.

That analysis was wrong, and `harness/session.py:14` says why:

> Topstep is a day-trading programme: no swing trading, no overnight holds.

Auto-flattening starts 15:08 CT. The 18.6% assumed a median 159-bar hold
across roughly two sessions. **It has to resolve inside one.**

Re-run with the session boundary as a third absorbing state:

```
lots   side   P(green)   P(bust)   P(flat at bell)
   1   LONG       0.4%     35.3%          64.3%
   3   LONG       6.5%     69.6%          23.9%
   5   LONG      10.8%     80.1%           9.1%
   8   LONG      12.3%     84.8%           2.9%
```

**Exactly inverted.** One lot cannot reach +$845 in a session — 64% of the
time it is simply flattened at the bell. Size is what makes the target
reachable, and the earlier "small is optimal" result was an artifact of
allowing a hold the rules forbid.

## 57.2 Entry time, and the interior maximum

More session left means more clock to cover 85 points, and the open carries
2.09x the midday move (s54.8).

```
entry at 09:35 ET, LONG      P(green)   P(bust)   P(flat)
  3 lots                       12.2%     80.0%      7.8%
  4 lots                       13.9%     82.6%      3.6%
  5 lots                       14.6%     83.7%      1.6%   <- maximum
  6 lots                       14.4%     84.5%      1.1%
  8 lots                       13.6%     85.9%      0.6%
 10 lots                       11.9%     87.7%      0.4%
```

A genuine interior maximum, and entering at the open beats 8 lots entered at
any hour. Too small and the target is out of reach; too large and the stop
sits inside a single bar's noise (10 lots stops at 6.1 points, well under one
5-minute bar).

**LONG not SHORT**: tied on P(green) at this size, but long has the better
expected balance in every non-resolving case, because the index drifts. That
drift REVERSED in 2022 (13.8% long vs 18.9% short), so this is a bet on
regime, not a demonstrated edge, and it is worth about 1pp.

## 57.3 The literature agrees, and names the exception

Dubins & Savage: bold play maximises P(reaching a goal) in a subfair game,
w <= 1/2 <= r. Every configuration here IS bold play — each risks the whole
cushion in one shot — so the size question is purely about cost, not boldness.
The relevant refinement is the "primitive casinos in the presence of
inflation" line, where a per-play erosion of the fortune breaks bold play's
optimality. A fixed $3.22/lot against a fixed cushion is exactly that shape,
and it is why the size curve has an interior maximum instead of running to
the position limit.

## 57.4 The order, as actually armed

```
5 lots MNQ LONG, market, at 09:35 ET 2026-09-08
  native stop-loss   52 ticks  = $130.00  -> balance $<REDACTED> if hit
  native take-profit 341 ticks = $852.50  -> balance $<REDACTED> if hit

P(green) 14.4%    P(bust) 83.9%    P(flat at bell) 1.7%
```

**14.4%, not the 14.6% derived in s57.2.** That figure came from a 55.4-tick
stop -- the exact cushion divided by the point value. The armed order is 52
ticks, and the number reported must be the one the order will actually get:
re-measured on the same 1,032 sessions at exactly 52/341, it is 14.44%.

### Why 52 and not 54

A stop is a MARKET order on fill, so slippage comes out of the cushion after
the stop level, and 09:35 is deliberately the fastest tape of the day. The
first version armed 54 ticks and its guard checked the NOMINAL landing
balance, which passed comfortably and was misleading:

```
stop ticks   lands       breaches floor if stop slips   P(green)
        54   $<REDACTED>                    5.4 ticks      14.44%
        52   $<REDACTED>                    7.4 ticks      14.24%
        50   $<REDACTED>                    9.4 ticks      13.66%
        48   $<REDACTED>                   11.4 ticks      13.18%
```

Measured RTH slippage is 4 ticks (research/32-exit-slippage-was-never-measured.md), so 54 left only 1.4 ticks of
headroom. **52 costs 0.20pp of P(green) and buys 2 ticks of protection**; the
next two ticks after that cost four times as much. The guard now tests the
SLIPPED landing balance, not the nominal one.

### The honest landing range

If the stop fills, the balance lands between **$<REDACTED> and $<REDACTED>** depending
on slippage, and breaches $<REDACTED> only if the stop slips 7.4 ticks or more --
nearly twice the measured figure, but not impossible on a fast open.

### Failure handling

Both legs are **native broker-held OCO**. A separate resting limit has orphaned
itself twice in this project, and an orphan does not merely linger -- it opens
a position in the opposite direction when it fills. `take_profit_ticks` was
added to `harness/broker.py` for this, mirroring the stop's sign rule.

After placement the script VERIFIES both legs are resting. If fewer than two
are, it places a separate limit as a fallback and logs the orphan risk. That
is a deliberate trade: an accepted stop with a silently dropped take-profit
leaves a 5-lot long running unattended to the bell, which is unbounded on the
give-back, and a bounded orphan risk beats an unbounded position.

Pre-flight aborts: canTrade false, balance moved more than $60 (the entire
size/stop/target arithmetic derives from one specific cushion, and silently
re-deriving it would be the worst failure available here), position already
open, working orders present, inside the flatten window, slipped stop would
breach the floor, or the date is not 2026-09-08. The date-guard abort path was
executed live before arming, not merely dry-run -- `--dry-run` skips the date
check, so testing it that way would have exercised nothing.

## 57.5 What each outcome actually means

```
$<REDACTED>   14.4%   green. Combine alive, back to even, $845 recovered.
$<REDACTED>-018  83.9%   NOT green. $8-18 of room left against a $500 daily limit
                     -- arithmetically alive, practically finished. No trade
                     of any size fits. The account becomes a SHADOW vehicle
                     only: it can still measure live fills and slippage, which
                     has research value, and nothing else.
flat at bell  1.7%   position closed at 15:08 CT wherever it stands.
```

The 83.9% case is worth naming precisely, because "bust" and "$18 of room"
feel different and are not. There is no version of this where the account
trades again without a reset.

## 57.6 What this is and is not

Expected value is negative. This does not beat the market and nothing in it
contradicts the 13,601 trials that found no edge. It maximises the probability
of touching one number before another, given no skill, under a hard session
boundary and a $154.58 cushion -- and 14.4% is what that is worth.

**Five chances in six that this account is finished by tomorrow afternoon.**
That is the arithmetic of being $845 down with $155 of room, not a property of
the plan. The plan is the best available version of a bet that was already
close to lost.

## 57.7 Why not fire immediately? Measured, not assumed

2026-09-07 23:55 CT. Asked whether to fire now rather than wait for 09:35 ET.
Barrier odds say fire now; execution says do not, and execution wins.

Re-measured on **1-minute** bars including the overnight session (1,768,689
bars, 1,292 trading days, one instrument per day so no roll is crossed), armed
bracket +85.25 / -13.00, held to the 15:08 CT flatten:

```
enter 23:49 CT (overnight)     P(green) 14.48%   P(bust) 85.21%
enter 08:35 CT (09:35 ET)      P(green) 13.39%   P(bust) 85.99%
                                        +1.09pp for firing now
```

Firing now wins on the barrier problem, because it buys ~15 hours of clock to
cover 85 points instead of ~6.5, and that outweighs thinner overnight
volatility. Note also that **both figures are below the 14.44% derived from
5-minute bars** -- finer resolution catches stop touches a 5-minute high/low
ordering missed. 13.4% was the truth for the planned open, not 14.4%.

### The book says otherwise

Sampled live at 23:51 CT:

```
bid 29750.50 x4    ask 29751.00 x2    spread 0.50 (2 ticks)
bid 29750.25 x8    ask 29750.75 x2
bid 29749.50 x7    ask 29750.00 x3
```

**Two to three contracts at the ask, against a 5-lot order.** A market buy
sweeps levels. RTH runs a 1-tick spread with thousands of contracts per
minute; this is a different venue wearing the same name.

Entry slippage is survivable -- it is one event and a limit order could avoid
it. The stop is not, and this is the number that decided it:

```
of 1,100 stop-outs from a 23:49 CT entry, when does the stop fire?
  OVERNIGHT (thin book)   1,065   96.8%
  RTH (deep book)            35    3.2%
```

**The stop fires overnight 96.8% of the time.** A 5-lot stop-market into a
book 2-4 deep can slip well past the 7.4 ticks that breaches $<REDACTED>. So
firing now does not merely cost a little execution quality -- it converts the
83.9% outcome from "stopped at $<REDACTED>, account technically alive as a shadow
vehicle" into "MLL breach, account hard-failed", in the overwhelming majority
of cases.

**Decision: wait for 09:35 ET.** The +1.09pp is real and is smaller than what
it costs. And it requires nothing from the user either way -- both bracket
legs are broker-held OCO, so the trade needs no attendance.

## 57.8 Re-derived at 1-minute resolution — the size holds, the number is a range

research/58-brackets-resolved.md showed that 5-minute bars misresolve bracket geometry, and the whole
size choice for this trade came from 5-minute bars. Re-derived on 1,245 full
RTH sessions of 1-minute data, armed bracket exactly (+85.25 / -13.00 pts):

```
lots at 09:31    P(green)   |   entry minute (5 lots)   P(green)
   3              12.77%    |   09:31                    14.70%
   4              14.70%    |   09:35  <- armed          14.70%
   5              15.42%    |   09:45                    14.14%
   6              15.42%    |   10:00                    11.49%
   7              15.02%    |   10:30                    12.21%
  10              15.34%
```

**5 lots is confirmed, and 09:35 is confirmed** — the entry decays sharply
after about fifteen minutes, which is consistent with s54.8's finding that the
open carries 2.09x the midday move.

### The number is 13.4%-14.7%, not a point

Three defensible constructions give three answers:

```
5-minute bars, 1,032 sessions, RTH                        14.44%
1-minute, full trading-day series, 15:08 CT cut,
  half-sessions included                                  13.39%
1-minute, 1,245 full RTH sessions only                    14.70%
```

They differ on which sessions count and where the day is cut, not on anything
substantive. **The honest statement is 13.4%-14.7%, and the spread is the
uncertainty.** Quoting any one of them to three significant figures would be
false precision. Nothing here changes the order: 5 lots, 09:35, stop 52 ticks,
target 341 ticks.

## 57.9 CORRECTION — the 2022 reversal does not apply to the armed order

§57.2 justified LONG over SHORT and warned:

> That drift REVERSED in 2022 (13.8% long vs 18.9% short), so this is a bet on
> regime, not a demonstrated edge, and it is worth about 1pp.

**That warning was measured on a different bet.** It came from 5-minute data
at ONE lot, where the target is +422 points and the journey takes days of
accumulated drift. The armed order is FIVE lots, target +85.25 points, stop
-13.00, resolving in hours. Re-run at 1-minute resolution with the exact armed
bracket, explore only:

```
  year     n  LONG green  SHORT green    edge
  2021   251      16.3%       13.5%      +2.8%
  2022   250      14.4%       12.0%      +2.4%
  2023   248      14.9%       12.9%      +2.0%
  2024   249      12.9%       13.7%      -0.8%
   ALL   998     14.63%      13.03%     +1.60%
```

**2022 does not reverse at this geometry — long wins it by 2.4pp.** The year
that goes the other way is 2024, and by 0.8pp, which is close to a tie. Long
wins 3 of 4 years and 1.60pp overall.

So the side choice is better supported than §57.2 claimed, not worse. **This
correction moves a number in the flattering direction, which is the direction
to distrust**, so: the effect is still only 1.6pp, it is still not a
demonstrated edge, and one year still goes against it. Nothing here upgrades
the trade from 14.6% — it only removes a caveat that was attached to the wrong
configuration.

The mechanism is also no longer "drift". An 85-point target resolving in hours
accumulates almost no drift; whatever produces the 1.6pp at this horizon is
not the multi-day equity premium §57.2 invoked, and this note does not have an
explanation for it. Recorded as an unexplained empirical asymmetry rather than
dressed up.
