# 4. Validation Protocol — the "advice" half of the assignment

If the bot is the deliverable, this file is the most valuable thing in the folder.
The literature's clearest, most transferable lesson is not *which model to use* —
it is *how to avoid fooling yourself*.

## 4.1 Why standard ML validation fails on financial data

Financial series are not i.i.d. Random k-fold cross-validation leaks future
information into training and produces spectacular, entirely fictitious backtests.
López de Prado's framing is the standard reference.

Three specific leakage mechanisms to eliminate:

1. **Temporal leakage** — test data preceding training data. Fixed by walk-forward.
2. **Label overlap** — if a label spans N bars, train and test windows adjacent in
   time share information. Fixed by **purging** (drop training samples whose label
   window overlaps the test window).
3. **Serial correlation across the boundary** — fixed by **embargoing** (drop a
   further gap of samples immediately after the test window).

## 4.2 The methods, ranked

- **Walk-forward with purge + embargo** — the industry standard, and the most
  realistic simulation of live deployment. This is your primary protocol. Note the
  MNQ paper (arXiv:2605.17724) used exactly this, which is why its null result is
  credible.
- **Combinatorial Purged Cross-Validation (CPCV)** — López de Prado (2016).
  Generates many train/test *paths* rather than one, giving a *distribution* of
  performance instead of a point estimate. Arian et al. (2024) find CPCV superior
  for mitigating overfitting risk. Use it to get error bars on your Sharpe.
- See also arXiv:2512.12924, *Interpretable Hypothesis-Driven Trading: A Rigorous
  Walk-Forward Validation Framework for Market Microstructure Signals* — close to a
  template for how to do this properly on exactly this kind of signal.

Use both: **walk-forward for the honest deployment estimate, CPCV for the
distribution.**

## 4.3 Correcting for multiple testing — non-negotiable

The moment you try more than one configuration, your best backtest Sharpe is a
biased estimate. Two required corrections (Bailey & López de Prado):

- **Deflated Sharpe Ratio (DSR)** — adjusts the observed Sharpe for the number of
  trials, sample length, skew and kurtosis. Answers: *is this Sharpe distinguishable
  from the best of N random attempts?*
- **Probability of Backtest Overfitting (PBO)** — via combinatorially symmetric
  cross-validation; estimates the probability that the configuration you selected
  as best in-sample will underperform the median out-of-sample.

There is also a **minimum backtest length** result: the more configurations you try,
the longer a track record you need before an observed Sharpe means anything.

**Discipline to adopt: log every configuration you ever test, including abandoned
ones.** DSR requires the trial count N, and the natural human tendency is to forget
the failures — which inflates the correction exactly when you most need it.

## 4.4 Additional traps specific to this project

- **Look-ahead in features.** Any indicator using the current bar's close cannot be
  acted upon at that close. Off-by-one bar errors are the single most common source
  of fake backtest alpha. arXiv:2605.24564 addresses LLM-driven look-ahead bias.
- **Survivorship / contract roll.** Futures continuous series are stitched. Roll
  method (calendar, volume, open-interest; ratio- vs difference-adjusted) materially
  changes backtest results. Document your choice.
- **Simulated fills are optimistic.** This is not a theoretical concern here —
  Topstep explicitly polices it, prohibiting strategies that exploit unrealistic SIM
  fills, tight brackets and auto-breakeven for favourable simulated execution. A
  strategy that only works in SIM is both worthless *and* a rules violation.
- **Implementation risk.** arXiv:2603.20319 quantifies portfolio-backtest error from
  implementation choices alone — a previously unquantified error source.
- **Regime dependence.** 2021–2025 spans a very particular volatility history.
  A system validated only there is not validated for 2026.

## 4.5 Minimum bar before risking money

Adopt these as gates, in order:

1. Strategy is specified **before** seeing the test data (hypothesis-driven, per
   arXiv:2512.12924) — not discovered by sweeping parameters.
2. Positive under **walk-forward with purge + embargo**, across ≥3 OOS windows.
3. **DSR > 0** given the honest count of configurations tested.
4. **PBO** acceptably low (well under 50%).
5. Survives a **cost-sensitivity sweep**: still positive at 2× your assumed
   commission and slippage. If it dies at 2× cost, it is a cost-model artefact.
6. Survives a **permutation test** — shuffle the labels; your result should
   collapse. (The MNQ paper's p = 0.135 is what failing this looks like.)
7. Forward-tested on **live SIM** for a meaningful sample before funding.

Anything that clears all seven is worth a Combine fee. Anything that clears fewer
is a research project, not a strategy.
