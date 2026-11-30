# 46. The cost artifact — why so many backtests look significant

2026-09-06. Found independently by three separate sweeps on the same day, in
three unrelated strategy families. It is the most transferable methodological
result this project has produced.

## 46.1 The error

Compute a t-statistic on **net** P&L (after transaction costs), treating each
**trade** as an independent observation. Both halves are wrong, and they
compound.

**The cost half.** A fixed cost per round turn is large, constant, and
perfectly reliable. A rule firing 10 times a session at $3.22 subtracts
$32.20 every single session with zero variance. A t-test on net P&L therefore
detects the *commission* with enormous confidence and reports it as a finding
about the market. **Any sufficiently frequent rule will look significantly
negative.**

**The clustering half.** Trades within one session overlap in time and share
a regime, so they are not independent draws.

**But the two halves are NOT equal, and I initially overstated the second.**
Decomposed on the 92 classic-indicator cells:

```
cell                trades/s  gross$  naive net t  per-trade gross t  per-session gross t
rsi_meanrev    h 3    4.0     -2.28      -4.87          -2.02              -1.89
vwap_reversion h12    3.2     -7.11      -4.58          -3.15              -2.59
macd_cross     h 3    3.6     -0.27      -3.13          -0.24              -0.27
```

Almost the entire collapse happens in the **gross-vs-net** column. The
clustering correction was 0.90-1.36 on those cells — **median 1.00, max 1.44
across all 92** — not the 2-3x I first wrote.

The 2-3x figure came from the time-of-day sweep, whose buckets contain EVERY
bar in a window and therefore overlap heavily. Edge-triggered rules (fire once
on a crossing, not continuously) are already de-overlapped, so there is little
left to correct.

**So: clustering matters when a rule is continuously in the market; gross-vs-
net matters always.** `macd_cross` h3 is the clean demonstration — gross
-$0.27/trade, naive t -3.13, corrected t -0.27. Pure commission, no
clustering component at all.

## 46.2 What it produced, three times over

| sweep | cells "significant" on per-trade NET | on clustered GROSS |
|---|---|---|
| time-of-day (105 cells) | 29 — **all negative** | **0** |
| classic indicators (92 cells) | 10 at t < -3 | **0** |
| ICT / SMC (216 cells) | 16 — **all negative** | **0** |

The single starkest case: ICT **liquidity sweep, t = -6.14** on per-trade net,
which is **T = -0.97** scored correctly. A result that looked overwhelming was
the fee schedule.

It also invalidated this project's own headline claim from earlier the same
day — research/40-fair-value-gaps.md §40.7 — where FVG-retracement's "reliably wrong, t = -7.86"
turned out to be gross t = -1.96. I reported that number to the user before
catching it.

## 46.3 The correct method

**Significance on GROSS P&L, one observation per SESSION.**

`strategy_bench.stat_sessions()` does this. Report net P&L separately for
economics — net is what you earn, gross is what you can make claims about.

Costs belong in the *decision* ("does this clear $3.22?"), not in the
*significance test* ("is this distinguishable from noise?"). Conflating them
answers the wrong question with false confidence.

## 46.4 Why this probably matters beyond us

Retail strategies are marketed with win rates and equity curves, rarely with
significance tests. But where backtests do report statistics, the per-trade
convention is near-universal — and high-frequency rules are exactly the ones
retail systems favour. The artifact runs in the direction of making frequent
strategies look *worse*, which is not the direction that sells anything, so it
is unlikely to explain inflated marketing claims.

Where it does bite is the inverse trade: "strategy X reliably loses, so fade
it." That reasoning is common, and it is what this artifact manufactures.
Which leads to the second half of the result.

## 46.5 Inverting a loser almost never works

**The inverse pays the round turn twice.** A rule earning `m` per trade has an
inverse earning `-m - 2 x $3.22 = -m - $6.44`. So a strategy must lose more
than **$6.44/trade gross** before flipping it is worth anything at all.

Across the three sweeps: 38 ICT cells were below the -$6.44 threshold on NET
and **none on gross**; the best inverse across 92 classic-indicator cells
reached t = +1.73. Not one qualified.

So the appealing idea that popular losing strategies are tradeable in reverse
is, on this instrument at retail cost, false. The losses are the fee.

## 46.6 Standing rule

Any significance claim in this project from here uses gross P&L per session.
`stat()` in the bench now carries a warning in its docstring; `stat_sessions()`
is the one to use. Every earlier result computed the other way is suspect and
should be re-scored before being relied on.


## 46.7 A second accounting artifact, same class — the price series inflates P&L

2026-09-07, found in research/52-fvg-cross-instrument.md §52.6. Not a significance error like §46.1, but
the same shape: a number computed correctly in one context and carried into
another.

`data/mnq_5m_continuous.json` is **ratio back-adjusted** to the last contract.
Its 2021 prices are 1.171x the actual traded prices, 2022 ~1.15x, 2024 ~1.07x;
the mean over the explore tranche is **1.135**. So a real 10-point move in 2022
prints as 11.5 points on that series and books **$23.00 instead of $20.00**. The
series is scored at $2.00 a point, but each of its points is only ~$1.74 of
actual market.

```
FVG continuation, MNQ explore, gap>=5 pts, hold 60, entry bar <= 16
  old ratio-adjusted series                net $17.55/trade   t 2.49
  same trades, actual traded prices        net $14.92/trade   t 2.48
```

**Every dollar figure computed through `short_horizon.bars()` /
`mnq_5m_continuous.json` on the explore tranche is overstated by ~13.5% on
average and ~17% in 2022** — the year that carries most of the surviving
results. That loader is used by `sh_lab`, `payout_lab`, `strategy_lab`,
`strategy_bench`, `fvg_lab`, `long_horizon`, `null_gate`, `overlay_lab` and
`replay`, i.e. most of the project. Anything reading a different file has not
been checked.

**t-statistics are essentially unaffected** (2.49 -> 2.48), because the scaling
is constant within a contract era and cancels in mean/sd. So unlike §46.1 this
does not overturn any significance claim. It does mean every "$X per trade",
"$Y per session" and payout/drawdown figure quoted from explore should be read
about 13% high, and any economics that were marginal at those numbers are
worse than they looked.

Cost figures are unaffected — $3.22 is a real dollar amount, not a series
quantity — which makes the *ratio* of edge to cost worse by the same 13%.

The fix for future work is to use the raw front-month Databento files
(`data/_5m_rth_*.json`, built by `cs_build.py`), which carry actual traded
prices. `fvg_cross_instrument.py decompose` reproduces the table above.
