# 15. Can Missing History Be Treated as a Noise-Variance Allowance?

**No** — and the reason is more useful than the answer.

Run `python3 missing_data_analysis.py` for the numbers below.

## 15.1 The confusion the idea rests on

Two distinct failures get conflated:

| | What it is | What fixes it |
|---|---|---|
| **Overfitting** | You **selected** a model because it fit noise | Handle it *at selection time* — DSR with an honest trial count, or don't select on a short sample |
| **Overconfidence** | You **believed** a result more than the sample supports | Wider error bars |

Inflating variance fixes the second. It cannot touch the first, because
**the selection already happened.** Pick the best of 200 variants on 41 sessions
and that pick is contaminated regardless of how honestly you report its
confidence interval afterwards. Variance inflation is a statement about your
uncertainty, not a correction to your search.

## 15.2 What 41 sessions can actually establish

ProjectX gives ~41 sessions ≈ **246 trades**. The papers use 944 ≈ 5,664.
You have **4.3% of the sample.**

Smallest edge detectable at 80% power, against $100 per-trade noise:

| Sample | Detectable edge |
|---|---|
| 246 trades | **$15.84/trade** |
| 5,664 trades | $3.30/trade |

$15.84/trade at R:R 1.5 requires a **47.0% win rate.** For scale, both MNQ
papers found ~50–51% against a **51.8% base rate** — i.e. nothing. **41 sessions
can only see edges far larger than anything anyone has reported on this
instrument.** Below that threshold you are not measuring, you are guessing.

## 15.3 What the DSR does to a short sample

A genuinely handsome-looking result on 246 trades (Sharpe 0.138):

| Trials admitted | DSR | Verdict |
|---|---|---|
| 1 | 0.985 | established |
| 20 | 0.602 | not established |
| 100 | 0.354 | likely selection bias |
| 500 | 0.184 | likely selection bias |

The same Sharpe, differing only in how many variants you admit trying. On a
short sample it collapses almost immediately. **That is the machinery working
correctly, not an obstacle to route around.**

## 15.4 The legitimate version — and why it also fails

There *is* an honest way to use a short sample: treat the literature as a prior
and update. A prior centred on no edge is well justified — two independent MNQ
studies found nothing.

Prior `edge ~ N(0, 3)` dollars/trade:

| Observed edge | Sample | Posterior mean | P(edge > 0) |
|---|---|---|---|
| $5.00 | 41 sess | **0.91** | 63.1% |
| $5.00 | 944 sess | 4.18 | 100.0% |
| $20.00 | 41 sess | **3.63** | 90.9% |
| $20.00 | 944 sess | 16.72 | 100.0% |

Read the 41-session rows: even a **$20/trade observed edge — enormous** — drags
the posterior only to $3.63, because 246 trades against $100 noise carries
almost no information. The Bayesian framing doesn't rescue you either. It just
states honestly that you learned very little.

**This is the closest thing to a "yes" available**: you may proceed on a short
sample *provided* you carry a sceptical prior and accept that your posterior
will barely move. That is a legitimate epistemic position. It is not a
substitute for data, and it will not certify a strategy.

## 15.5 The practical point

**All of this is moot. The missing data costs $0.** Databento gives $125 in free
credits and `ohlcv-1m` is a compact schema.

> Spending statistical ingenuity to avoid a free download is a bad trade.

## 15.6 What the 41 sessions ARE good for

Real work, available now, none of it requiring statistical power:

- **Validating the data pipeline** end to end — `integrity_report`, roll handling,
  timestamp normalisation against live bars.
- **Measuring real slippage** (`costs.calibrate_from_fills`). This is a mean of a
  low-variance quantity, so it converges in dozens of fills, not thousands. It
  replaces the last assumption in the cost model.
- **Debugging execution and the risk governor** against real fills.
- **Confirming indicators compute correctly** on live data.

Do all four now. They are on the critical path, they use the data you already
have, and they do not touch the questions that need 944 sessions.
