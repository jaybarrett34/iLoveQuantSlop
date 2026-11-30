# 67. VPIN — better prediction, worse decision, for the second time

2026-09-08 ~07:00 CT. VPIN (Easley, López de Prado & O'Hara 2012), the
volume-synchronised probability of informed trading, claims to forecast
volatility and order-flow toxicity. Volatility is the one thing this project
has established as predictable (research/47-the-guru-sweep.md §47.4), so the only question worth
asking is whether VPIN adds anything **over ATR** — which OFI (research/51-h5-decided.md) and a
30-feature gradient-boosted ensemble (research/56-machine-learning.md) both failed to do.

## 67.1 A leakage error, caught by the number being too good

The first run used interleaved folds (`idx % k == f`) and reported an
incremental OOS R² of **+0.0202**. That is leakage: adjacent observations
share 59 of the 60 bars in the forward window, so an interleaved split puts
near-duplicates on both sides. research/47-the-guru-sweep.md §47.4 used whole-year blocks for
exactly this reason and I did not.

Re-run leave-one-YEAR-out, explore only, stride 10 to cut overlap:

```
                OOS R2      per year
ATR only       +0.1458   +0.204 +0.154 +0.099 +0.127
VPIN only      -0.0725   -0.109 -0.110 -0.066 -0.005
ATR + VPIN     +0.1615   +0.215 +0.175 +0.111 +0.145
incremental    +0.0158   positive in all four years
```

**VPIN is the first feature tonight to add anything over ATR.** +0.0158, about
an 11% relative improvement on the magnitude model, and positive every year.
Standalone it is worthless (-0.0725, worse than predicting the mean), so it
acts purely as a correction term on ATR rather than as information in its own
right.

## 67.2 And then the decision test

Same trades, $120/$240 bracket, sizing calibrated to identical average
exposure:

```
               sizing rule   avg    ruin
                      flat  2.00   29.5%
                   1 / ATR  2.00   24.8%
      1 / (ATR x VPIN adj)  2.00   27.5%
```

**Better prediction. Worse decision.** Adding the feature that improves OOS R²
by 11% makes ruin 2.7pp WORSE than plain ATR.

## 67.3 This is now a replicated result, not an anecdote

```
                       prediction metric        ruin
GBM quantile (n/56)    pinball -14.5% (better)  23.1% vs ATR 21.7%  worse
VPIN     (here)        OOS R2  +11%   (better)  27.5% vs ATR 24.8%  worse
```

Two independent features, two different loss functions, same reversal. The
mechanism proposed in research/56-machine-learning.md §56.3 holds up: a fitted conditional estimate
shrinks toward the mean, so the sizing it produces varies **less** than raw
ATR's does and adapts less aggressively on the dangerous days. Fitting to
squared error or pinball loss is not fitting to ruin.

**Working rule for this project: a feature must be validated on the DECISION,
not on the fit. Nothing gets into the sizing model on R² alone.**

## 67.4 Honest limits

One combination rule was tested — `ATR x (1 + 0.5 z(VPIN))`. A different
functional form might behave differently, and this is not a proof that no use
of VPIN helps. What it does establish is that the obvious use, the one an R²
improvement would motivate, makes things worse.

The VPIN construction also uses bulk volume classification on 1-minute bars
rather than tick data, which is the standard approximation but an
approximation.

Trials: 3 feature sets x (R², ruin) + 1 leakage re-run = **7**. Ledger ~13,673.

## 67.5 I tested my own mechanism and it failed

§67.3 proposed a mechanism: fitted conditional estimates **shrink toward the
mean**, so the sizing they produce varies less than raw ATR's and adapts less
on dangerous days. That explanation makes a sharp, falsifiable prediction —
if under-adaptation is the problem, then deliberately **over**-adapting should
help. Size on `1/ATR^k` and ruin should keep falling past k=1.

Single-seed sweep looked like confirmation, with an interior optimum:

```
     k    ruin ($120/$240)   ruin ($80/$160)
   0.0        30.3%              35.8%
   1.0        25.9%              33.1%
   1.5        25.4%   <- best    32.5%   <- best
   2.0        25.7%              32.8%
   3.0        27.2%              34.1%
```

k=1.5 beat the standard k=1 by 0.5pp in **both** geometries, which looked like
a replication. Five seeds, paired, says otherwise:

```
     k   mean ruin     min     max
   0.0       31.2%   30.3%   31.7%
   1.0       27.1%   25.9%   27.7%
   1.5       27.1%   25.4%   28.1%
   2.0       27.3%   25.7%   28.0%

paired (k=1.0 - k=1.5) per seed:
   +0.55pp  -0.12pp  -0.47pp  -0.40pp  +0.60pp   mean +0.03pp, signs mixed
```

**k=1.5 is not better than k=1.** The 0.5pp gap was one seed's noise, and the
apparent two-geometry "replication" was the same seed used twice.

### What that does to the explanation

Adaptation itself clearly helps: flat sizing is 31.2% against 27.1% at k=1,
and that survives every seed. But **the response is flat between k=1 and k=2**,
so more aggressive adaptation does nothing — which is precisely what the
shrinkage story predicted it would not be.

**So the shrinkage mechanism in §67.3 is wrong, or at least not sufficient.**
The GBM and VPIN are worse than ATR for some other reason. The most likely
candidate now is simpler: they add **estimation noise** without adding
decision-relevant information, and noise in a sizing rule is strictly harmful
regardless of how the rule is scaled.

The empirical result in §67.2 and research/56-machine-learning.md §56.3 stands untouched — fitted
features really do make ruin worse, twice, independently. Only my explanation
for it was wrong, and it took ten minutes to find out because the explanation
happened to predict something checkable.

**Practical upshot: keep `1/ATR`, exponent 1.** There is no gain available
from tuning it, and the flat response around the optimum is itself the useful
finding — the rule is insensitive, which means it needs no calibration and
cannot be overfit by choosing k.

Trials: 6 exponents x 2 brackets + 4 multi-seed = **16**. Ledger ~13,689.

## 67.6 The replacement mechanism, and this one survives its own test

§67.5 killed the shrinkage explanation and proposed a simpler one: fitted
features add **estimation noise** without adding decision-relevant
information, and noise in a sizing rule is harmful at any scaling. That is
also falsifiable — inject pure noise with zero information into the sizing
signal and ruin should degrade monotonically.

Size on `1/(ATR * exp(sigma * eps))`, eps standard normal, 5 seeds each:

```
  sigma  mean ruin     min     max   vs clean
   0.00      27.1%   25.9%   27.7%    +0.00pp
   0.10      27.5%   26.7%   27.8%    +0.35pp
   0.25      28.1%   27.2%   28.7%    +0.96pp
   0.50      30.4%   29.3%   31.6%    +3.30pp
   1.00      32.4%   31.3%   32.9%    +5.27pp
```

**Monotonic, and the magnitudes land exactly on the observed penalties:**

```
GBM quantile (research/56-machine-learning.md)   +1.4pp  ~ sigma 0.25-0.50
VPIN         (§67.2)      +2.7pp  ~ sigma 0.45
```

Pure noise at a multiplicative error of roughly **30-45%** — an entirely
ordinary amount for a fitted conditional estimate — reproduces the whole
penalty that the gradient-boosted quantile model and VPIN each paid. No
information transfer needs to be invoked at all.

**Sufficiency, not necessity.** This shows noise ALONE can account for the
observed degradation. It does not prove that is what happened in either case.
But it is quantitative, it predicted the right magnitude before being fitted
to it, and it survives the test that killed the previous explanation.

### The sharper rule this gives

research/67-vpin.md §67.3 concluded "validate on the decision, not the fit". This
sharpens it into something a person can apply before running anything:

> A feature added to the sizing model must reduce the estimate's error by MORE
> than the estimation noise it introduces. An R² gain of 11% (VPIN) is not
> enough if fitting it costs 30-45% multiplicative noise — and for any feature
> with a small true effect, it never will be.

That is why ATR keeps winning. It is not a better predictor than the ensemble
— research/56-machine-learning.md showed the ensemble fits better. **ATR is measured, not estimated.**
It carries no parameter error, so it pays no noise penalty, and against a
decision objective that is worth more than the fit.

Trials: 5 noise levels x 5 seeds = **25**. Ledger ~13,714.

## 67.7 ATR window length — free to choose, and the mechanism over-predicts

Direct consequence of §67.6: if ATR wins because it is measured rather than
estimated, its **window** should still trade estimation noise (short windows,
relative error ~1/sqrt(w)) against staleness (long windows). There should be
an interior optimum. I have used ATR14 and ATR30 all project without checking.

$120/$240, 59,880 trades, calibrated to 2.00 lots, 5 seeds each:

```
 ATR window  rel noise  mean ruin     min     max
      5 min      0.447      38.3%   37.9%   38.8%
     10 min      0.316      38.2%   37.6%   38.6%
     20 min      0.224      37.6%   37.0%   38.2%
     30 min      0.183      37.9%   37.6%   38.5%
     60 min      0.129      38.0%   37.5%   38.7%
    120 min      0.091      37.7%   37.4%   38.2%
    240 min      0.065      37.4%   36.8%   37.7%
       flat          -      43.0%   42.1%   43.6%
```

**Any ATR beats flat by ~5pp. No window beats another by more than 0.9pp**,
and the min/max ranges overlap almost completely across a **7x range of
estimation noise**.

### Where the mechanism is wrong about magnitude

§67.6 calibrated the noise penalty: sigma 0.25 costs +0.96pp, sigma 0.50 costs
+3.30pp. ATR5 carries roughly 0.38 more relative error than ATR240, which
predicts a penalty around **+2 to +3pp**. Observed: **+0.9pp.**

Directionally right — longer really is very slightly better, monotone-ish —
and **quantitatively too pessimistic by 2-3x**. The reason is that ATR window
length is not a pure noise dial: a short window is noisier but also more
RESPONSIVE to genuine regime change, so the extra noise is largely offset by
less staleness. The injected-noise experiment had no such offset because
injected noise carries no information by construction.

So §67.6 stands as an explanation of the GBM and VPIN penalties, where the
added estimate genuinely carried nothing, and does NOT transfer to parameter
choices within a measured statistic, where shortening the window buys
responsiveness along with the noise.

### The practical result

Combined with §67.5's flat exponent response:

> **`1/ATR` sizing is worth ~5pp of ruin and has no parameter worth tuning.**
> The exponent is flat from k=1 to k=2. The window is flat from 5 to 240
> minutes. Neither can be overfit by choosing well, and neither punishes
> choosing badly.

For a rule that has to survive contact with a human at 09:35 on a Tuesday,
insensitivity is worth more than optimality.

Trials: 7 windows x 5 seeds + flat = **40**. Ledger ~13,754.
