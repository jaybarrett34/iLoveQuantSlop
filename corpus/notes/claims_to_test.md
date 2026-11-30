# Marketed claims, recorded verbatim so results can be scored against them

Collected 2026-09-06. These are what the strategies are SOLD as. Recording
them before testing so the comparison is honest rather than retrofitted.

| claim | source type | our measurement |
|---|---|---|
| ICT Order Blocks: **70-75% win rate** | strategy marketing | pending |
| ICT Fair Value Gaps: **65-70% win rate** via liquidity sweeps | strategy marketing | FVG continuation win rate ~50%, t=+1.79; **retracement significantly NEGATIVE, t=-7.86** (research/40-fair-value-gaps.md) |
| Kill zones (London/NY open): **15% higher success than random timing** | strategy marketing | pending |
| VWAP filter on momentum: **62% average win rate** | strategy marketing | pending |
| Mean reversion generally: **55-65% win rate** | strategy marketing | pending |
| Standalone Order Blocks "often underperform"; confluence lifts to **~54%** | same source, contradicting itself | pending |

## Why the win-rate framing is itself misleading

A win rate is not an edge. research/38-studying-the-losses.md measured the user's own trading at a 55%
win rate that still LOST money, because winners were 7.6 ticks and losers
15.4. Any claim quoted as a win rate without an accompanying payout ratio is
unfalsifiable marketing.

So every result in this family gets reported as: **win rate, mean $/trade,
t-statistic, and the noise ceiling for the trials spent.** A 70% win rate at
1:3 reward-to-risk is a losing strategy; a 40% win rate at 3:1 is a winning
one.

## The cost floor every claim must clear

$3.22 per round turn, measured live on this account (research/32-exit-slippage-was-never-measured.md, research/35-protective-bracket.md):
$1.22 fees plus 4 ticks of slippage. On MNQ that is 6.4 ticks. Any strategy
whose median winner is under ~7 ticks is losing before it starts, regardless
of win rate.

Sources: strategy-marketing sites surfaced by search on 2026-09-06
(lunefi.com, phidiaspropfirm.com, quantum-algo.com, pineify.app). Treat these
as claims to be tested, not as evidence.
