# 3. Modelling Approaches — with honest out-of-sample results

Ordered by how much the evidence actually supports them for *this* use case
(retail-scale, micro futures, drawdown-constrained, personal machine).

## 3.1 Supervised direction prediction on OHLCV — NOT SUPPORTED

**The anchor result.** Mesfin, *Sequential Structure in Intraday Futures Data:
LSTM vs Gradient Boosting on MNQ* (arXiv:2605.17724, submitted 18 May 2026):

| | |
|---|---|
| Instrument | MNQ (Micro E-mini Nasdaq-100) |
| Period | 2021–2025, 944 trading days |
| Data | 5-minute OHLCV bars |
| Target | session close > 10:30 open by >10 points |
| Validation | walk-forward, three OOS periods |
| Base rate | **51.8%** |
| Gradient boosting (4 configs) | **50.00% – 50.89%** |
| LSTM | **50.59%** |
| Permutation p-values | 0.135 (best GB), 0.515 (LSTM) |

Author's conclusion: four years of single-instrument 5-minute OHLCV is
**insufficient** for reliable sequential ML intraday forecasting.

Why this matters so much: it is the *exact* instrument, the *exact* bar size, and
the *exact* model families a retail algo developer would reach for first — and it
is a clean, well-validated null result. Anyone building this bot should assume this
is the default outcome and require strong evidence to believe otherwise.

Compare arXiv:2103.13507 (Chinese equities, MLP + Markowitz) which reports positive
results — but on a different market, with cross-sectional selection available, and
without the same walk-forward rigour. **Cross-sectional** problems (rank 500 stocks)
are meaningfully easier than **single-instrument time-series direction**, because
they permit relative rather than absolute prediction. You do not have a
cross-section on one futures contract. Be careful importing results across that gap.

## 3.2 Volatility / volume forecasting — SUPPORTED

See `02` §2.5. This is the branch with replicated positive OOS results.
Recommended stack, in increasing order of ambition:

1. **HAR** on realized volatility (daily/session) — strong, cheap, robust baseline.
2. Add intraday seasonality component (multiplicative component GARCH,
   arXiv:2111.02376).
3. Only then consider HARNet / DeepVol-style architectures, and only if you can
   demonstrate improvement under `04`'s protocol.

Use the output for **sizing and stop distance**, not entry direction.

## 3.3 Deep learning on limit order books — REAL BUT OUT OF REACH

**DeepLOB** (arXiv:1808.03668) is the landmark: CNN + LSTM on LOB data, stable OOS
accuracy, and — notably — transfers to instruments not in the training set,
suggesting genuinely universal microstructure features. **BDLOB** (arXiv:1811.10041)
adds Bayesian dropout so predictive *uncertainty* can drive position sizing and
trade suppression — conceptually the most useful idea in this branch for your case.
**HLOB** (arXiv:2405.18938) is a more recent refinement.

**Why this is largely out of reach here, stated plainly:**
- These models predict moves over horizons of a few ticks/events.
- Capturing them requires low-latency execution and full depth-of-book data.
- Topstep **prohibits HFT**, bans VPNs outright, and requires API activity to
  originate from your personal device — so co-located or cloud execution is out
  (see `05` §5.5 for the precise scope of that rule).
- Realistic retail round-turn costs (§3.6) exceed the per-trade edge these models capture.

Cite the landscape; do not sink development time here. The one transferable idea is
**uncertainty-aware sizing** from BDLOB.

## 3.4 Deep reinforcement learning — HIGH COST, LOW EXPECTED YIELD

The literature is large and active: DeepScalper (arXiv:2201.09058, risk-aware
intraday RL), positional-context DRL for intraday trading (arXiv:2406.08013),
async double-duelling DQN for LOB signal execution (arXiv:2301.08688), market
making from LOBs (arXiv:2305.15821), modular RL optimal execution
(arXiv:2208.06244), and simulation environments — ABIDES-based gyms
(arXiv:2006.05574, arXiv:2511.02016), model-based LOB gyms (arXiv:2209.07823).

Assessment for this project: **the strongest results in RL-for-trading are in
execution and market making — problems where the objective is well-posed and the
counterfactual is measurable — not in directional alpha generation.** Two further
cautions:

- RL is extraordinarily easy to overfit on financial data; arXiv:2209.05559 exists
  specifically to address backtest overfitting in DRL crypto trading, which tells
  you how live the problem is.
- Market making and optimal execution are not available strategies to you: Topstep's
  SIM-exploitation rules explicitly prohibit scalping algorithms that exploit
  unrealistic simulated fills and rapid order placement for queue position.

**Recommendation: read for ideas, do not build here first.** A deterministic
rules engine with a well-designed risk layer will outperform a DRL agent you cannot
validate, and is far easier to reason about when it misbehaves with real money.

## 3.5 Uncertainty-aware and regime-switching approaches — PROMISING

The most defensible modelling posture given everything above:

- Predict **volatility regime** (this works).
- Predict **direction weakly or not at all** (this doesn't work).
- Let the system's decision be primarily **trade / don't trade / how big**,
  rather than **long / short**.
- Carry an explicit **uncertainty estimate** and shrink or suppress size when it is
  high (BDLOB's contribution, arXiv:1811.10041).

This reframes the bot from a predictor into a **risk allocator**, which is both
better supported by the literature and better aligned with the Topstep constraint.

## 3.6 The cost hurdle — the arithmetic that kills most ideas

Contract specs (CME):

| | MNQ | MES |
|---|---|---|
| Multiplier | $2 × index | $5 × index |
| Tick size | 0.25 index pts | 0.25 index pts |
| **Tick value** | **$0.50** | **$1.25** |

Retail futures round-turn commission is typically ~$1–2 for micros (varies by broker
and by prop programme fee structure — **verify against your actual Topstep/TopstepX
fee schedule, which I did not confirm and which may differ**). Add at minimum one
tick of spread/slippage on entry and exit for a market order.

Worked example, MNQ, assuming $1.50 round-turn commission and 1 tick of total
slippage across the round turn:

```
commission                     $1.50   (3 MNQ ticks equivalent)
slippage, 1 tick round trip    $0.50   (1 MNQ tick)
------------------------------------
total cost per round turn      $2.00   = 4 MNQ ticks = 1.00 index point
```

So a round turn costs roughly **$2.00, i.e. 4 MNQ ticks (1.00 index point)** all-in.
A strategy targeting a 10-tick winner and a 10-tick stop must therefore overcome a
**~20% drag on the gross edge** before it earns anything.

**This is why the Barber et al. result is what it is**, and it is why §3.1's null
result is so damaging: if you cannot predict direction, and every round trip costs
4 ticks, then *trading more* is strictly value-destroying. The clearest, highest-
confidence design implication in this entire research file:

> **Trade less. Size correctly. The number of trades per day is a risk parameter,
> not an activity target.**

`combine_sim.py` lets you vary the cost assumption directly — set `COST` and observe
how the pass-rate table shifts. It is the most sensitive input in the model.
