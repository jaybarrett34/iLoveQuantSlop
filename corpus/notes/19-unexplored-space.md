# 19. What's Actually Unexplored

The 501-trial sweep swept **one** dimension and froze eight:

| Dimension | What we tested | Space |
|---|---|---|
| **signal** | 6 families, 501 variants | swept |
| entry time | 10:30 ET, always | frozen |
| exit time | 15:55 ET, always | frozen |
| **stop** | none | frozen |
| **target** | none | frozen |
| **size** | constant | frozen |
| decision | one binary call per day | frozen |
| universe | MNQ only | frozen |
| horizon | ~5.5 hours | frozen |

Six families of *"which way will it go"* is one narrow corner — and the corner
the literature already said was empty.

## 19.1 🚨 The objective was wrong

Every one of those 501 trials maximised a **t-statistic**. The Combine does not
pay t-statistics. It pays:

> **P(reach +$2,000 before −$1,000, within 63 sessions)**

That is target-before-ruin, not Sharpe. Different problems, different optima:

| | Risk/trade | Pass |
|---|---|---|
| **Zero** edge, bad sizing | $25 | 0.0% |
| **Zero** edge, good sizing | $125 | **41.4%** |
| Real edge, bad sizing | $25 | 0.4% |
| Real edge, good sizing | $100 | 66.3% |

**A trader with no edge at all and correct sizing passes ~41% of the time. A
trader with an edge and bad sizing passes 0.4%.** Sizing is worth roughly 100×
more than the alpha we spent a day failing to find — and it needs no prediction,
only volatility forecasting, which `03` says is the one thing that works.

## 19.2 ~~New finding: stops HURT here~~ — **RETRACTED, see §19.2a**

> ⚠️ **This section is WRONG.** `exit_lab.py` applied the daily loss limit as a
> magic post-hoc truncation (`pnl = max(pnl, -500)`) and **never checked the Max
> Loss Limit against the intraday adverse excursion**. Per `05` §5.2 the MLL is
> evaluated on *unrealized* P&L continuously, so a wick through it liquidates
> the account. The sim let a large position ride through a 400-point drawdown
> and booked it as −$500.
>
> That made variance look free and produced two false conclusions: that stops
> hurt, and that bold play wins. Both are artifacts. Original text kept below
> for the record; corrected results in §19.2a.

### Original (flawed) analysis

`exit_lab.py` — coin-flip entries (zero directional edge by construction),
walking the real 5-min path. Only the exit rule varies.

| Stop | Target | Mean | SD | Worst day | **Pass (2 ct)** |
|---|---|---|---|---|---|
| **none** | none | +4.87 | 171.9 | −1076 | **59.3%** |
| 30 | none | −0.81 | 77.9 | −31 | 25.1% |
| 60 | none | +2.07 | 112.8 | −61 | 34.6% |
| 100 | none | +3.53 | 132.2 | −101 | 36.0% |
| 30 | 30 | −2.36 | 30.0 | −31 | 0.8% |
| 60 | 120 | −0.37 | 79.5 | −61 | 29.9% |

**The no-stop configuration wins by a wide margin**, and tight stop+target is
catastrophic (0.8%).

Two mechanisms, both worth internalising:

1. **Stops cost expectancy.** Mean goes from +4.87 to −0.81 with a 30-pt stop —
   classic stop-out, hit then recover. Every stop configuration has a *worse*
   mean than no stop.
2. **Variance is how you reach the target.** The raw distribution is
   right-skewed (+1.30, p95 = +254). Truncating variance raises **expiry** from
   10% to 50% — you simply cannot reach $2,000 in 63 sessions on a 78-point SD.

This is Dubins–Savage again (`08` §8.1): at ~zero edge in a target-before-ruin
game, **bold play wins.** Stops are timid play, and the clock punishes timidity
(`14` §14.2).

### The reason it isn't reckless

**The mandatory $500 daily loss limit already IS your stop.** It caps each day
at −$500 regardless. Adding a tighter stop on top doesn't add protection — it
only surrenders the right tail that gets you to the target.

That reframes the Labs account's most annoying rule as its most useful feature.

⚠️ **Caveats.** One bootstrap sim, coin-flip entries, 1–2 contracts, no
slippage modelling on stop fills (real stops fill worse than modelled, which
makes stops look *better* here than they are). Ruin is still 40–46% — this is
not a safe configuration, it is a *less bad* one. And it says nothing about a
strategy that has genuine edge, where timid play becomes correct.

## 19.2a Corrected: with the floor enforced, the picture reverses

`combine_lab.py` now converts the dollar limits into **points at the traded
size** and walks the real 5-min path, checking the MLL on the adverse wick.
That single fix changes everything, because size determines how fast you reach
the floor:

| Contracts | Points to hit DLL | Points to **kill the account** |
|---|---|---|
| 1 | 250.0 | 500.0 |
| 2 | 125.0 | 250.0 |
| 6 | 41.7 | 83.3 |
| 12 | 20.8 | **41.7** |

The 10:30→close move has sd ≈ 157 points. At 12 contracts the account dies on a
**42-point adverse excursion**, which happens constantly.

**Size sweep, before and after the fix** (coin-flip entry, no stop):

| Contracts | PASS (buggy) | PASS (correct) | ruin (correct) |
|---|---|---|---|
| 1 | 34.5% | **26.9%** | 64.5% |
| 2 | 51.5% | 23.9% | 74.8% |
| 6 | 70.3% | 12.8% | 85.4% |
| 12 | **74.8%** | — | — |

Bigger size went from monotonically *better* to monotonically *worse*. The
"optimal 12 contracts" was pure fiction.

**Exit grid, corrected** (coin flip, best cells):

| ct | stop | target | PASS | ruin | expire |
|---|---|---|---|---|---|
| 2 | 80 | 100 | **28.7%** | 68.2% | 3.1% |
| 2 | None | 100 | 28.1% | 70.9% | 1.0% |
| 1 | None | None | 26.9% | 64.5% | 8.6% |
| 1 | 20 | 50 | 0.0% | 10.0% | 90.0% |

**Stops are now neutral-to-mildly-helpful**, not harmful. Very tight stops still
fail — but through *expiry* (90% at 20/50), which is the clock constraint from
`14`, not a variance argument.

**Corrected conclusion: at zero directional edge, the best achievable pass rate
on this account is roughly 27–29%, with 60–75% ruin.** Not the ~41% claimed in
§19.1 — that figure came from `static_sim.py`, which models a *fixed* dollar
risk per trade rather than a real path, so it never gaps through its own stop.
Treat ~28% as the honest zero-edge baseline.

### What survives from §19.1

The core reframe still holds and is unaffected by the bug: **the objective is
P(target before ruin), not a t-statistic**, and sizing/exits matter enormously.
What changed is the *direction* of the sizing answer — small, not large.

## 19.3 Still unexplored, in priority order

1. **Sizing policy as the strategy** (§19.1). Dynamic size against remaining
   room and remaining clock. This is the highest-value unexplored dimension and
   it needs no directional signal at all.
2. **Exit rules beyond fixed-time** — trailing stops, time-decay exits,
   volatility-scaled targets. §19.2 only scratched a 3×3 grid.
3. **Entry time sweep.** 10:30 was inherited from a paper. The U/W profile says
   different times are different regimes.
4. **Holding period.** 5.5 hours is arbitrary; 30-min and 2-hour holds have
   very different signal-to-noise and cost ratios.
5. **Long-side hypotheses** the evaluator couldn't score (`18` §18.2) — a whole
   class went unevaluated.
6. **Regime gating to trade fewer days.** Everything concentrated in 2022;
   trading only high-vol regimes cuts cost and concentrates exposure.
7. **Execution alpha.** Limit vs market fills. Cutting 0.86 → 0.5 points of
   friction is a *guaranteed* gain requiring no prediction.
8. **Multi-instrument** — MES, M2K, and cross-instrument divergence.
9. **Level-based signals** — needs raw per-contract prices (`18` §18.5).

## 19.4 The honest reframe

The project has been hunting directional alpha for a game that doesn't require
it. At zero edge with correct sizing the pass probability is ~41%; the entire
501-trial search was chasing something worth less than getting the bet size
right.

**That is not a reason to stop searching — it is a reason to search the right
dimension.** Items 1, 2 and 7 need no forecasting ability whatsoever.
