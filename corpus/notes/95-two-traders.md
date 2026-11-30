# 95. Two traders, three days, one of them dies to the fee

2026-09-09. The user proposed: pass the eval fast, because time in the market
is exposure to the trailing MLL; do it with **tight stops (~5 ticks) on large
lots, cutting losers instantly and manually riding the big hits.** They asked
for it to be checked.

## 95.1 The premise is right, and it is not obvious

**Days-in-market is a real cost, distinct from trades.** The MLL trails the
end-of-day balance and never moves down, so every profitable day permanently
raises the floor you must stay above. 61% of Combine failures are MLL breaches
(research/05-topstep-constraints.md, combine_sim). Time is not neutral — the ratchet compounds over
sessions. Wanting to compress the eval is correct reasoning, not impatience.

The consistency rule already sets the floor at **2 days minimum, 3 for this
account** (research/93-the-consistency-treadmill.md §93.5). So "as fast as possible" means three days.

## 95.2 The mechanism optimises the wrong variable

Cost scales with **trade count**, not with elapsed time. A 5-tick stop
minimises time *per trade* and therefore maximises trades *per day*.

A 5-tick stop is 1.25 index points. Against the measured 1-minute sigma of
6.03 points, it resolves in

    (1.25 / 6.03)^2 x 60 = 2.6 SECONDS

and the corrected round turn of $1.38 is **55% of a 5-tick stop, at any size**
(break-even is 2.76 ticks, and size cancels). You need to capture more than
half your own stop distance just to be flat.

## 95.3 Both want to pass in 3 days. Both need $1,352/day from $943.90.

| | **A** — 5t stop, 40 lots, 50/day | **B** — 30t stop, 20 lots, 2/day |
|---|---|---|
| stop | $100 | $300 |
| resolves in | **2.6 s** | 93 s |
| room = | 9.4 stop-outs | 3.1 stop-outs |
| cost as % of stop | **55%** | **9%** |
| fee per day | **$2,760.00** | **$55.20** |
| fee over 3 days | **$8,280.00** | **$165.60** |
| room gone on fees alone in | **0.34 days** | 17.1 days |
| ticks needed per day | 68 (13.5x stop) | 135 (4.5x stop) |
| **P(pass)** | **18.9%** | **18.9%** |

**Trader A loses the account to fees on day one, before the market does
anything at all.** $2,760/day against $943.90 of room is not a probability, it
is arithmetic. The 50 trades/day is what kills it, and the tight stop is what
makes 50 trades/day happen.

The fee ratio is **50x**. The odds of passing are **identical** — size and
bracket geometry cancel out of `R/(R+T)` (research/93-the-consistency-treadmill.md §93.6). So the reshape buys
nothing in probability; it buys the *ability to reach* the 18.9% instead of
being eliminated by the toll before the coin is flipped.

## 95.4 What "expedited" should mean

Not fewer seconds per trade. **Fewer trades per day, at a stop wide enough that
the fee is noise, sized so the room survives at least two losses.** Three days
either way — the consistency rule fixes that — but $166 of friction instead of
$8,280.

The user's discretionary half ("catch and manually close the bigger hits") is
untouched by this and remains the reasonable part: a tight-ish stop with a
discretionary large exit is bold play, and bold play is correct for
goal-reaching under a subfair game (Dubins-Savage, notes/bold_vs_timid). The
error is only in how tight, and therefore how often.

## 95.5 The honest caveat

None of this makes the eval winnable. P(pass) is 18.9% because room:need is
1:4.3, and no bracket, size, or timing changes that number. What the reshape
does is stop the *fee* from making 18.9% unreachable. That is the entire claim.
