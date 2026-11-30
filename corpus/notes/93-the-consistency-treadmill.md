# 93. The consistency treadmill — a lucky day is worth less than nothing

2026-09-09. "If I get lucky on higher tick but still reserved swings, does that
change my targets for payout on XFA?" Yes. On two of the three doors a lucky
day moves the finish line away faster than it moves you toward it.

## 93.1 The three doors respond in opposite directions

| door | rule | effect of one lucky day of $L |
|---|---|---|
| **$50K Combine** | best day <= 50% of the $3,000 target; exceeding RAISES the target to L/0.50 | target becomes **2L** while you gained **L** |
| **XFA Consistency** | largest day / total net <= 40%, cap $6,000 | you must now reach **2.5L** of net |
| **XFA Standard** | 5 winning days of $150+, payout <= 50% of balance, cap $5,000 | **pure gain** — adds 0.5L of payout, no ratio penalty |

Sources: `combine_sim.py` header (help.topstep.com/8284197, /8284208) and
research/05-topstep-constraints.md §5.3 (help.topstep.com/8284215).

## 93.2 The marginal dollar above the ceiling is NEGATIVE

Combine, past the $1,500/day ceiling. Shortfall = target - profit = 2L - L = L:

    d(shortfall)/dL = 2 - 1 = +1

**Every dollar you win above $1,500 in a day adds $1 to what you still need.**
Not "less useful" — actively backwards.

XFA Consistency: need = L/0.40 = 2.5L, have L, so shortfall = 1.5L.

    d(shortfall)/dL = +1.50

**Every dollar above the consistency ratio creates $1.50 of extra work.**

## 93.3 On the live account, where it becomes vivid

90000004 at $<REDACTED> — that is **-$1,056.10 of profit against the $<REDACTED>
start**, so it needs +$4,056.10 to reach the $<REDACTED> pass. Ceiling $1,500/day.

| one day of | target rises to | you would be at | still short |
|---:|---:|---:|---:|
| $1,500 | $<REDACTED> | $<REDACTED> | $2,556.10 |
| $2,000 | $<REDACTED> | $<REDACTED> | $3,056.10 |
| $3,000 | $<REDACTED> | $<REDACTED> | $4,056.10 |
| **$4,056.10** | **$<REDACTED>** | **$<REDACTED>** | **$5,112.20** |

**The bottom row is the whole finding.** Trading exactly to $<REDACTED> in one
session lands you on the pass balance and leaves you **further from passing
than when you started** — $5,112 short instead of $4,056.

Minimum winning days at the ceiling: ceil(4,056 / 1,500) = **3**, assuming zero
losing days in between. And the room is $943.90 against a $1,500 ceiling, so a
single maximum-size day going the wrong way cannot even be afforded — the
account covers **0.63** of one.

## 93.4 What "reserved swings" should actually mean

The user's instinct — bigger ticks but *reserved* — is the correct shape, and
the ceiling is a ratio, not a tick count:

- **Combine: stop the session at +$1,500.** Not a risk rule, an arithmetic one.
  Past it you are paying $1 to move $1 backwards.
- **XFA Consistency: keep any day <= 40% of cumulative net.** Early on, when net
  is small, that ceiling is brutally low — which is why the door wants at least
  three days before it will look at you.
- **XFA Standard: no ratio penalty at all.** If a day gets away from you and
  runs big, this is the door to route to. It is the only one of the three that
  is unambiguously happy about a lucky day.

So the answer to "does it change my targets" is: on Standard, no — it raises
your payout. On the other two it raises your *target faster than your balance*,
and the correct response to an unusually good day is to stop trading it.

## 93.5 "I could 50x and get lucky and pass TODAY" — no, and not for a risk reason

**Passing in a single session is arithmetically impossible.** Pass requires
`total_profit >= max($3,000, best_day / 0.50)`. In one session
`total_profit = best_day = L`, so:

    L > $1,500  ->  target is 2L, and L >= 2L has no positive solution
    L <= $1,500 ->  target is $3,000 > L

No value of L passes. **Minimum is TWO days of exactly $1,500** (best day
exactly 50% of the target). For 90000004, sitting at -$1,056.10 of profit,
the minimum is **three**. This is not a probability statement; there is no
lucky draw that does it.

## 93.6 And size does not change the odds AT ALL

At zero edge, `P(target before floor) = R / (R + T)`. Size scales BOTH the room
and the target by the same factor, so it cancels exactly. On 90000004:

| size | room (ticks) | need (ticks) | P(pass) |
|---:|---:|---:|---:|
| 1 | 1,888 | 8,112 | **0.189** |
| 5 | 378 | 1,622 | **0.189** |
| 10 | 189 | 811 | **0.189** |
| 20 | 94 | 406 | **0.189** |
| 50 | 38 | 162 | **0.189** |

Identical to three decimals. **Size does not change whether you pass. It
changes how fast you find out.** This is research/87-geometry-is-frequency.md — geometry sets frequency,
never expectation — arriving as a sizing result.

What size *does* decide is how long the account survives an ordinary minute.
Against the measured 1-minute sigma of 6.03 points (24 ticks):

| size | room lasts | DLL @$500 | survives |
|---:|---:|---:|---:|
| 1 | 1,888t | 1,000t | 41.7 min |
| 10 | 189t | 100t | 4.2 min |
| 20 | 94t | 50t | 2.1 min |
| **50** | **38t** | **20t** | **0.8 min** |

50 micros is also exactly the cap on a $50K (5 minis / 50 micros at 10:1,
research/05-topstep-constraints.md §5.2). So the maximum permitted size buys **48 seconds** of ordinary
noise and buys **zero** additional chance of passing.

The user's own objection — "especially if I'm limited in contracts after" — is
the right one and generalises: **the size that passes must be a size you can
keep trading.** A 50-lot approach that survived to funding would face the same
$500 DLL as a 20-tick stop, permanently.

*Caveat on the target itself:* research/05-topstep-constraints.md §5.2 tags the $3,000 figure
`[unverified]` — consistent across third-party sources but not found in a
single primary table — while `combine_sim.py` records it as verified against
help.topstep.com/8284197 on 2026-08-26. Worth confirming on the dashboard in
the same look that settles the $252.50 MLL question.
