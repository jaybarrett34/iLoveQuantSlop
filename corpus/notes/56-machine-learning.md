# 56. Machine learning, applied properly, twice

2026-09-07. The question was whether MODEL CLASS was ever the constraint —
research/47-the-guru-sweep.md swept 620 rules, but every one was a threshold a human wrote down. A
gradient-boosted ensemble can find interactions nobody thought of. So it got
30 features, full capacity, and both targets.

**It was not the constraint. Not on direction, and not on risk.**

## 56.1 Experiment A — the overfit control, done as a control

`ml_ceiling.py`. 41,109 explore samples, 30 backward-only features, 12-bar
horizon, leave-one-YEAR-out so overlapping labels and intra-session
clustering cannot flatter it. Every configuration run twice: real labels, and
labels permuted **within year** so the base rate is preserved.

The base rate is not 0.5. The index drifted up, so 53.63% of these windows are
up and always-long earns +$1.818/trade gross with no skill at all. Accuracy is
reported against that, not against a coin.

```
      capacity    labels split     acc  vs base    AUC   gross$     net$
 high capacity      real   in  0.9260  +0.3897  0.979  +66.286   +63.07
 high capacity      real  out  0.5060  -0.0303  0.498   -0.958    -4.18
 high capacity  shuffled   in  0.5728  +0.0365  0.622   +1.950    -1.27
 high capacity  shuffled  out  0.5339  -0.0024  0.504   +2.130    -1.09

      moderate      real   in  0.6733  +0.1370  0.755  +30.816   +27.60
      moderate      real  out  0.5157  -0.0206  0.505   -0.402    -3.62
      moderate  shuffled  out  0.5348  -0.0015  0.505   +1.968    -1.25
```

Two gaps, and they are the whole finding:

**Capacity is real.** In-sample AUC 0.979 on real labels, and **0.622 on
PURE NOISE** — the model memorises permuted labels. So the out-of-sample null
cannot be dismissed as underfitting. This model can fit anything.

**There is nothing to fit.** Real out-of-sample AUC **0.498** against shuffled
**0.504**. Real is a hair *worse* than noise. The model's OOS gross is
−$0.958/trade against always-long's +$1.818 — with 30 features and full
capacity it does not merely fail to add skill, it destroys the drift.

And the number worth remembering: **an in-sample backtest of this model reads
+$63.07 per trade net.** The same model, same features, same code, one year
forward: −$4.18. That is the most vivid overfitting demonstration this project
has produced, and it took eight fits.

## 56.2 Experiment B — point it at risk instead

Direction is closed. So predict what actually ends accounts.

`ml_risk.py`. The target is **maximum adverse excursion** — not where price
ends (|move|, research/47-the-guru-sweep.md §47.4) but how far it went against you during the
hold. A trade closing +$40 after touching −$130 is a winner that killed a
$120 stop. Side is a coin, so each bar contributes two samples with identical
features (long: the drop; short: the rise), and the model learns the pooled
adverse distribution.

Quantile regression at α=0.90, because sizing to a stop asks "how bad does
this plausibly get", not "how bad on average" — and squared error shrinks
exactly the tail you care about. Scored by pinball loss against an
unconditional-quantile baseline.

```
pinball, unconditional q90 baseline    16.564
pinball, conditional MAE model         14.157      14.5% better
realised coverage                       88.9%      target 90.0%
spearman(pred, actual)                  0.324

decile of predicted q90 -> actual q90
  d1  pred $ 80  actual $ 88        d6  pred $142  actual $151
  d3  pred $111  actual $110        d8  pred $170  actual $180
  d5  pred $131  actual $137        d10 pred $261  actual $279
monotonic across all ten deciles: True
```

Genuinely good: calibrated to within 1.1pp of nominal coverage, monotone in
all ten deciles, 3.3x spread from bottom to top. **MAE is also a distinct
quantity** — actual MAE correlates only 0.504 with actual |move|.

But note what the model actually learned. Predicted MAE correlates **0.923**
with predicted |move|. The two targets differ; our predictions of them barely
do. The model captured the shared volatility factor and none of MAE's
distinctive part.

## 56.3 The test that matters, and the answer nobody wanted

A better pinball loss is not the objective. §54.8 is the cautionary tale:
clock sizing looked like a 40% ruin reduction until every rule was forced to
carry identical average exposure. So — same discipline, calibrated by binary
search to exactly 2.00 contracts, out-of-sample predictions only, real
bracketed outcomes, 20,000 paths across five seeds with common random numbers.

```
BRACKET $120/$240, 4 trades/day, 20 days, avg 2.00 contracts

                rule        mean ruin      min     max
                flat            27.5%    27.1%   28.2%
    1/ATR14 (1 feat)            21.7%    20.6%   22.6%
   1/GBM |move| (30)            23.8%    22.7%   24.7%
  1/GBM MAE q90 (30)            23.1%    22.0%   23.9%
```

**Dividing by ATR — one raw number, no model, no fitting — beats both
30-feature gradient-boosted ensembles.** Same ordering at the $80/$160
bracket (33.8% vs 35.4% / 35.8%).

The mechanism is not mysterious. The GBM predicts a *conditional* quantile,
and conditional estimates shrink toward the mean; the sizing it produces
varies less than raw ATR's does, so it adapts less aggressively to the
dangerous days. The model was fit to minimise pinball loss. Pinball loss is
not ruin.

**Optimising the prediction is not optimising the decision.** The GBM is
14.5% better at the stated loss and worse at the thing we actually want. This
is the fourth objective-function reversal in the project and the most
expensive-looking one, since it arrived with sklearn attached.

## 56.4 What is actually established

1. **Conditional sizing works and is worth ~6pp of ruin** — 27.5% → 21.7% at
   equal average exposure. That is real, and it agrees with §54.5's
   vol-tercile result from a completely different construction.
2. **All of it is captured by ATR14.** Thirty features and a tuned ensemble
   add nothing over one number that has been on every chart since 1978.
3. **Direction is closed by a much stronger argument than 620 rules.** A model
   that provably memorises noise finds nothing out of sample.

So: yes, there are other ML models. No, they do not help. The constraint was
never the hypothesis class — it is that the information is not in the price
history, and a bigger function approximator cannot conjure what is not there.

**This is a sizing result, not an edge.** It lowers ruin at zero directional
edge. It does not make expectancy positive, and nothing here should be read
as a signal.

Trials added to the ledger: ~12 configurations (2 capacities x 2 label sets
for direction, 1 quantile model, 6 sizing rules x 2 brackets). Features and
seeds are recorded in `results/ml_ceiling.json` and `results/mae_model.json`.
