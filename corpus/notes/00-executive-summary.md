# Executive Summary

> **CURRENCY WARNING.** The body below was written early and last revised
> 2026-09-08. Eleven notes (88-98) postdate it and several change numbers used
> throughout. Read §0 first; it supersedes the body where they disagree.

## 0. What changed after this summary was written (2026-09-08 -> 09-09)

**The cost constant was wrong by 57%.** `bracket_1m.COST` = $3.22 assumed 4
ticks of slippage. Measured against the live book on 311 matched fills:
slippage is **+0.16 ticks/fill (se 0.13, median 0.00)** — statistically zero.
True round turn **~$1.38** (research/88-the-cost-was-too-high.md §88.8). Consequences: the "below ~11
minutes you are betting against your own fee" rule becomes **~2 minutes**;
break-even is **2.76 ticks**, not 6.4. COST is still $3.22 in code, deliberately
— ~50 notes were computed against it. Every ruin figure it feeds is roughly
halved; no verdict flips.

**There was never a hidden fee.** research/88-the-cost-was-too-high.md §88.5 claimed $0.86/contract the API
"never surfaces". Wrong — `/api/Trade/search` returns BOTH `fees` ($0.36/fill)
and `commissions` ($0.25/fill); only the first was summed, and it was divided by
closed trades instead of fills. 2 × $0.61 = **$1.22/round turn**, and the
662-fill reconciliation closes to an implied start of **exactly $0.00**
(research/88-the-cost-was-too-high.md §88.7).

**17.8% of the depth corpus is a dead feed.** `ts` is the WRITE time, not the
quote time, so a dead recorder emits fresh timestamps carrying a stale book and
a staleness check cannot see it. Identical-quote run lengths are bimodal
(12,364 / 9,633 / 7,258 / then 96), so 29,255 rows are dropped. **Always read
depth via `depth_load.py`** (research/88-the-cost-was-too-high.md §88.9).

**Direction: 1,000 more cells, still nothing.** Prior-day features × follow/fade
× 100 geometries on 969 sessions: family-wise **p = 0.569**, the best cell at
the **43rd percentile** of its own null (research/89-yesterday-does-not-pick-a-side.md). Project trial count
**14,868**; the DSR bar moves only 2.806 → 2.815, because it grows like
√(2·ln N) — **the trial-count objection to running more tests is spent.**

**Bracket geometry is trade frequency in disguise.** E[gross] = 0 for every
(S,T); widening buys time, never edge (research/87-geometry-is-frequency.md). Size cancels out of
P(target before floor) entirely — it changes how fast you learn the outcome,
not the outcome (research/93-the-consistency-treadmill.md §93.6).

**The consistency rule makes a one-session pass impossible.** Pass needs
profit ≥ max($3,000, best_day/0.50); in one session profit = best_day, and
L ≥ 2L has no positive solution. Minimum **two** days, three for a drawn-down
account. Past $1,500/day every extra dollar **adds** $1 to what you still need
(research/93-the-consistency-treadmill.md).

**The XFA is a different game and passing fast expedites nothing.** It opens at
$0 with its own floor and a **stricter** 40% consistency ratio; its payout
counters start fresh. The Standard door pays **≤50% of balance** — you cannot
withdraw what you have not doubled — which is what made the earlier XFA model
too generous (research/90-the-rules-are-the-object.md §90.6, research/94-the-xfa-is-a-different-game.md).

**The first surviving positive result in the project is behavioural, not
market.** Across 536 own round turns, trades taken WITH the last 5 bars ran
**+$1.49/contract** vs **−$4.01** for fades (win rate 50.9% vs 36.9%);
family-wise permutation p = 0.000, and it survives drop-the-tail, size=1, the
prior-loss control and per-day splits. **It is NOT momentum** — mechanical
with-trend is a coin over 21,423 trades. It is *selection*, so it licenses
**removing fades**, never adding trades (research/96-your-fades-are-the-leak.md). Unconfirmed forward; one of
two accounts does not show it.

**New branch: memecoins.** Scoped against real sources, nothing built or
traded. Base rate **81.9% rug** (arXiv:2608.20271, 6.4M tokens); best classifier
**MCC 0.3947**, collapsing to ~0 cross-platform. The gating number —
**P(3x before the rug)** — is in no source found, and the public dataset is
**CC BY-NC (non-commercial)** (research/97-memecoin-scoping.md, /98).

Research date: 2026-08-26. Scope: arXiv literature on intraday/day-trading modelling,
consolidated against the actual rule surface of a Topstep funded-account programme,
with an eye to an automated implementation.

## The five findings that matter

1. **Direction prediction at intraday horizons is close to a dead end.**
   The single most on-point paper — Mesfin, *Sequential Structure in Intraday Futures
   Data* (arXiv:2605.17724, May 2026) — tests gradient boosting and LSTM on **MNQ**
   (the exact instrument a Topstep trader would use), 944 sessions of 5-minute bars
   over 2021–2025, walk-forward across three OOS windows. Base rate 51.8%. Best
   gradient boosting 50.89%, LSTM 50.59%. Permutation p-values 0.135 and 0.515.
   **No configuration beat the base rate.** Treat any claim of intraday directional
   alpha from OHLCV alone as guilty until proven innocent.

2. **What *is* predictable is volatility, volume, and order flow — not direction.**
   Realized-volatility forecasting (HAR, HARNet, DeepVol) and intraday volume
   forecasting show genuine, replicated out-of-sample skill. Order-flow imbalance
   explains contemporaneous returns strongly and predicts them weakly for seconds
   to a few minutes, decaying fast. The implication is structural: **edge lives in
   sizing, timing and execution, not in calling the next bar.**

   > **SUPERSEDED IN PART (research/51-h5-decided.md, research/84-corpus-audit.md s84.3).** The contemporaneous half
   > replicated on this project's own book data (corr +0.71, R2 ~0.50). The
   > *forward-predictive* half did NOT: H5 measured order-flow fade at t=+1.01
   > (30s) and +0.60 (60s) against a required 3.0, and `|OFI20|` adds
   > **incremental OOS R2 -0.005** to magnitude. Volatility forecasting is the
   > part that survived — re-verified at walk-forward OOS R2 +0.144 in research/84-corpus-audit.md,
   > against -0.0005 for signed return. Read this claim as "volatility and
   > volume, not order flow, and never direction."

3. **The binding constraint on a Topstep bot is the trailing drawdown, not the
   profit target.** Independently corroborated two ways: industry data attributes
   ~70% of evaluation failures to drawdown breaches, and my own Monte Carlo of the
   $50K Combine reproduces this (61% of zero-edge paths die on the Max Loss Limit).

   > **SUPERSEDED for the account actually purchased (research/14-static-25k-recalibration.md, research/84-corpus-audit.md s84.3).**
   > This holds for the $50K *trailing* account it was written for. The $25K
   > Static has a floor fixed at $<REDACTED> that never trails, one fee and no
   > resets — research/14-static-25k-recalibration.md s14.2 finds the binding constraint there is **the clock,
   > not the drawdown**. Check which account type you are reasoning about before
   > applying this.

4. **Observed prop-firm pass rates are consistent with the median participant
   having roughly zero edge.** My simulation gives a **16.9% Combine pass rate at
   exactly zero expectancy**; published industry figures are ~14% pass and ~7% ever
   receiving a payout. You do not need to posit that traders are unusually bad —
   a fair coin plus a $2,000 trailing drawdown produces the observed carnage.

5. **API automation is prohibited at the final stage — with one unresolved
   loophole.** Topstep permits automated strategies in the Trading Combine and
   Express Funded Account, but its own docs state plainly: *"Automated trading via
   the ProjectX API is prohibited in the LFA"* (Live Funded Account). VPNs are
   banned outright, and API activity must originate from your personal device — no
   cloud, no VPS.
   **But note the scope of that wording.** The LFA ban names *the ProjectX API*
   specifically. Automation bridges (TradersPost, PickMyTrade) reach Topstep through
   **Tradovate** credentials instead, and vendors claim this is permitted in funded
   accounts. No primary Topstep source confirms or denies it. **Get this answered by
   Topstep support in writing before building anything that assumes an automated
   LFA** — it decides whether the bot's ceiling is XFA payouts or live capital.
   See `05-topstep-constraints.md` §5.5 and §5.5a.

## The honest bottom line

The literature does not support "find an ML model that predicts the market."
It weakly supports a narrower proposition: **a rules-based system whose edge is risk
control and execution discipline, operating in a regime it can actually detect
(volatility/volume state), may convert a small or even zero raw edge into a
materially higher probability of passing a drawdown-constrained evaluation.**

The steepness of the gradient is the actionable fact. From `combine_sim.py`:

| True edge / trade | Combine pass rate |
|---|---|
| −$4.00 | 6.5% |
| $0.00 | 16.9% |
| +$6.00 | 45.3% |
| +$11.00 | 72.1% |
| +$21.00 | 97.2% |

A ~6 percentage-point win-rate improvement moves pass probability from 6% to 72%.
Equally, cost and slippage — which are a *guaranteed* negative drift — move you down
this table every single trade. **Cost control is the highest-confidence lever
available**, because it is the only one that does not require predicting anything.

See `01`–`06` for the detail and `refs/bibliography.md` for the annotated sources.

---
**2026-09-14 (research/100-the-tape-we-never-tested.md).** Every prior sweep in this project was RTH-only —
`short_horizon.bars()` filters to 09:30–16:00 ET, so research/40-fair-value-gaps.md–47's 620 guru
cells never saw 72% of the CME day, including the session the user actually
trades. `globex_bench.py` fixes that (24h, 1-minute, multi-symbol). 800 new
cells; zero clear the ceiling. Best candidate (03:30 ET drift) was refuted by
the original authors' own decay paper, which our bars independently replicate.
The scraped retail canon is gross-adverse in the overnight book. `demo_harness.py`
re-scores on consistency, not total P&L.
