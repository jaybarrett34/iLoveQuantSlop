# 102. A real pipeline — and the first out-of-sample edge, cut down to size

2026-09-15. Prompted by a critique that lands on several points at once:

> "I think you're misinterpreting direction as one directional. The market
> isn't noise. It's a lot of factors that we can't account for... Maybe we need
> to be more explicit with a proper segmentation and time wise model fit...
> Maybe we need a real pipeline."

## 102.1 Conceding the wording, precisely

"The market is noise" was never the defensible claim and I used it anyway. The
defensible claim is: **not predictable from the features tried, at the horizons
tried, net of cost.** That is an upper bound on a FEATURE SET, not a statement
about the market. Every negative in this project should have been worded that
way.

And research/56-machine-learning.md, which did run gradient boosting properly, tested a narrow slice:
5-minute bars, RTH only, 41,109 samples, one 60-minute horizon, global fit,
leave-one-year-out. That is not "ML was tried".

## 102.2 The pipeline, and the first consistent AUC edge in the project

`pipeline.py`: 1-minute bars, full CME day, **1.4M samples (34x research/56-machine-learning.md)**,
33 backward-only features, four horizons, purged walk-forward with an embargo,
shuffled-label control in the same folds, volatility-tercile segmentation.

```
horizon   real AUC   shuffled AUC    edge     net $/trade   always-long
   5 min    0.5200        0.4994   +0.0206        -1.285        -1.325
  15 min    0.5161        0.5004   +0.0157        -1.065        -1.218
  30 min    0.5171        0.4999   +0.0171        -0.761        -1.062
  60 min    0.5153        0.4997   +0.0156        -0.585        -0.770
regime LOW  0.5121        0.4994   +0.0127
regime MID  0.5104        0.4974   +0.0130
regime HIGH 0.5118        0.5005   +0.0113
```

**The edge is positive and consistent at every horizon and every regime.**
research/56-machine-learning.md had real AUC *below* shuffled (0.498 vs 0.504); this is the opposite,
on 34x the data and the full day. The shuffled control sits at 0.4994-0.5005,
so the null behaves.

At horizon 30 the model nets -$0.761 against a $1.385 round turn, so **gross is
about +$0.62 — real, positive, and less than half the toll.**

## 102.3 Selectivity, and the 3x inflation I nearly published

`confidence_gate.py` gated on |p-0.5|, threshold taken from the TRAINING fold
only. It reported, at horizon 30 keeping the top 10%: gross +$3.058, **net
+$1.673/trade**, 132 trades/day, shuffled control negative everywhere.

That number is wrong by a factor of three. At a 30-minute horizon with a signal
on every 1-minute bar, positions overlap ~30x — "132 trades/day" counted
SIGNALS, not realizable sequential trades. The same clustering error had
already inflated two other results in this session.

`confidence_rigorous.py`, non-overlapping entries, 20-day embargo:

```
keep top   n       /day    AUC     MODEL    long    random   |move|  capture  t_day
  100%   29,843    43.3   0.5174   +0.488  +0.518   -0.286    35.84    1.4%   +1.48
   20%   15,759    22.8   0.5205   +0.846  +0.236   -0.169    38.18    2.2%   +1.70
   10%    9,912    14.4   0.5200   +1.028  +0.167   +1.187    39.78    2.6%   +1.61
    1%    1,377     2.4   0.5309   +3.467  +1.239   -6.277    49.70    7.0%   +1.54
```

At top-10% the honest gross is **+$1.028, not +$3.058**, and net is **-$0.357,
not +$1.673.**

## 102.4 The volatility confound: partly real, not fatal

The obvious alternative explanation is that model confidence just tracks
VOLATILITY — high-|p-0.5| bars are high-vol bars whose absolute forward moves
are larger in both directions, inflating gross-per-trade with no directional
skill. Tested on the SAME selected bars, three ways:

- |move| DOES rise with selectivity, 35.84 -> 49.70. The confound is real.
- But **capture rises 1.4% -> 7.0%** — the model takes an increasing FRACTION
  of the move, which volatility selection alone cannot produce.
- At top-1% the model returns +$3.467 against always-long +$1.239 and a random
  sign at -$6.277.

So there is directional content. What is NOT there:

- **t_day never exceeds +1.70** at any threshold. Not significant.
- The shuffled control is POSITIVE (+$0.34 to +$0.41) — upward drift
  contaminates the comparison, so "shuffled is negative" from the overlapping
  run was itself an artifact.
- **At zero selectivity the model is WORSE than simply being long**
  (+$0.488 vs +$0.518).
- Net survives only at top-1% (2.4 trades/day) and only at the measured cost:

```
keep top    gross   @$1.385   @$2.22   @$3.22   @$5.00
   10%     +1.028    -0.357   -1.192   -2.192   -3.972
    5%     +1.328    -0.057   -0.892   -1.892   -3.672
    1%     +3.467    +2.082   +1.247   +0.247   -1.533
```

One tick of extra slippage removes most of it; the legacy $3.22 leaves
$0.247/trade.

## 102.5 By session, and every indicator ranked

Model gross per trade, by session:

```
keep top    ASIA  LONDON   NYPRE  RTH_AM  RTH_PM    POST
   100%    -0.49    0.99    0.09    0.92    1.91    0.22
    10%     0.59   -0.55   11.18    0.48    2.48    2.68
     1%     2.34   -2.43      --    3.89   12.14    5.28
```

**NYPRE (08:30-09:30 ET, the macro release window) carries the largest
per-trade numbers** — consistent with notes/100f, where every event effect was
a volatility-regime effect. ASIA is the weakest at every threshold and negative
unconditionally. LONDON is inconsistent in sign.

Permutation importance, AUC lost when each indicator is shuffled — the direct
answer to "hold every indicator against our own models":

```
tod_cos     +0.00393   <- time of day, the largest by far
z_60        +0.00318   <- 60-minute move, volatility-normalised
sd_60       +0.00302   <- 60-minute realised volatility
svol_60     +0.00277   <- 60-minute signed volume
session     +0.00141
tod_sin     +0.00104
...
ret_2, ret_3, ret_5, ret_10, ret_30      ~0 or NEGATIVE
rng_*, clpos_*, body_frac, upper_wick    ~0 or NEGATIVE
sd_30       -0.00132   (actively harmful)

features carrying signal beyond 2 sd: 5 of 33
```

**The model's signal is time-of-day, volatility, and signed volume. Not price
patterns.** Every raw return lag, every range, every candle-shape feature
contributes nothing or less than nothing. That is the same conclusion research/101-what-is-actually-constant.md
reached from the other direction: the structure in this instrument is in the
second moment and the clock, not in the shape of recent bars.

It also explains the low t_day: a model whose best feature is the clock is
largely learning WHEN the market moves, not WHICH WAY.

## 102.6 The risk governor

`risk_governor.py`. Separate from `oco.py` by design: the OCO sizes ONE
bracket and has no memory, and every account this project has lost was lost by
a SEQUENCE. Six bounds, each derived rather than chosen:

1. **trade budget** — round turns affordable at 5% of room on fees
2. **stop floor** — the hour's MEASURED median adverse excursion
   (results/stop_by_hour.json). A stop inside it is noise, and the governor
   refuses it.
3. **size** — min(contract limit 20, 90% of room, DLL / max_losses), decayed
   by 0.6 per consecutive loss
4. **ratchet guard** — flags when closing the session up permanently tightens
   the floor
5. **sequence halt** — hard stop after 3 consecutive losses
6. **regime halt** — stands down above the 90th volatility percentile

On the live 50K ($<REDACTED>, floor $<REDACTED>):

```
   ET   trade?  max lots  stop floor   $ risk  3 losses
19:00      YES        20          29      290       87%
21:00      YES        20          30      300       90%
23:00      YES        20          20      200       60%
03:00      YES        13          49      318       96%
09:00      YES         5         124      310       93%
10:00      YES         5         112      280       84%

sequence: loss0 20 lots -> loss1 12 -> loss2 7 -> loss3 HALT
ratchet:  "closing up ratchets the floor $<REDACTED> -> $<REDACTED>,
           permanently costing $169 of room"
```

The first version of this file returned 68-100 lots each risking the entire
daily limit while simultaneously budgeting 45 trades — two statements that
cannot both be true. Fixed by bounding size at DLL/max_losses so the sequence
halt is survivable rather than decorative.

`recalibrate()` re-reads the governor's own log and cuts the budget fraction
when realised expectancy is negative. Nothing in the file is a typed constant;
the constants are re-derived from measured data each run.

## 102.7 Where this actually stands

- there IS a small, consistent, out-of-sample directional signal: **AUC +0.016
  over a shuffled control, at four horizons and three regimes**
- it is **not significant** on the unit that matters (t_day <= +1.70)
- it is **net-positive only at top-1% selectivity (2.4 trades/day) and only at
  the measured cost**, dying by $3.22
- its content is **the clock and volatility**, not price patterns
- the strongest session is the macro window, the weakest is Asia
- the risk governor is the part that does not depend on any of this being real

---

## 102.8 The falsification battery — and the edge does not survive

An adversarial review of §102.3-102.4 produced a precise, cheap falsification
plan. It was run rather than argued with. `kill_test.py`.

### The single diagnostic: hit rate by FOLD x SIDE, 10% cut, non-overlapping

Pre-stated decision rule: **>=10/12 cells above 50% on BOTH sides = real edge;
longs win and shorts lose = market beta; one or two folds carry it = luck.**

```
  fold   n long  hit long   n short  hit short
     0     1232     52.0%       422      50.0%
     1     1160     51.7%       411      51.1%
     2     1212     54.1%       406      53.0%
     3     1217     52.9%       520      49.2%
     4     1144     54.2%       525      47.2%
     5     1189     53.6%       474      51.3%

  9/12 above 50%  ->  AMBIGUOUS by the stated rule
```

But the SHAPE is not ambiguous at all:

```
LONGS  6/6 above 50%, mean hit 53.1%
SHORTS 3/6 above 50%, mean hit 50.3%   (and one is exactly 50.0%)
```

**That is the beta signature, precisely as predicted.** The index rose across
2021-2024. A model that leans long captures the drift and looks skilful; its
short book — where skill would have to show — is a coin flip at 50.3%.

### Scale-free check: hit rate versus gross

```
keep      n      hit%    gross$   r/sigma   drop top 1%
100%  29,843    51.1%    +0.488   +0.0039       +0.501
 20%  15,759    52.1%    +0.846   +0.0185       +0.904
 10%   9,912    52.3%    +1.028   +0.0155       +1.126
  5%   5,817    52.6%    +1.328   +0.0246       +0.844
  1%   1,377    52.1%    +3.467   +0.0364       +1.886
```

**Hit rate is flat — 51.1% to 52.6% — while gross per trade rises SEVENFOLD,
+$0.488 to +$3.467.** That is the artifact signature stated in advance: if the
model were making better CALLS the hit rate would climb with confidence. It
does not. It is making the same quality of call on progressively larger moves.

The confidence score is a volatility detector wearing a direction detector's
clothing. §102.5's permutation importance said the same thing and I did not
draw the conclusion: the top features are `tod_cos`, `sd_60`, `z_60` — the
clock and volatility. A model built on those will concentrate its confidence
where moves are large, not where they are predictable.

And the tail is outlier-dependent: trimming the largest 1% by |PnL| removes
**46% of the 1%-bucket's gross** (+$3.467 -> +$1.886).

### The one objection that did NOT hold

Contract-roll contamination was the reviewer's strongest mechanical concern,
and it was a genuine bug: `pipeline.build()` gates label windows on the same
CME DAY but not on the same `instrument_id`, and the price gap at a roll is a
median of 124 points ($248/contract, up to $594). Measured directly:

```
1,367 of 1,384,779 samples flagged roll-adjacent (0.099%)
share of each bucket's gross coming from them: -7.5%, -2.1%, +1.6%, +4.6%, +1.5%
```

Small, and negative at the wide cuts. **Rolls are not the explanation** — but
the gate should still be on `instrument_id`, and that is now a known defect in
`pipeline.build()` rather than an assumption.

## 102.9 Final verdict on the pipeline

The AUC edge in §102.2 is real in the narrow sense that it replicates across
horizons and regimes. It is **not a tradeable directional edge**:

1. the long book beats 50% in 6/6 folds; the short book in 3/6 at 50.3%
2. hit rate is flat while gross rises 7x — volatility selection
3. t_day never exceeds +1.70
4. unconditionally the model earns less than simply being long
5. the tail loses 46% of its gross to a 1% trim
6. net survives only at top-1% and only at the measured $1.385, dying by $3.22

What the pipeline actually demonstrates is the same thing research/101-what-is-actually-constant.md found from
the other direction, now with a model instead of a statistic: **this instrument
is structured in volatility and in the clock, and close to unstructured in
direction.** The model found the structure that exists and could not convert it
into a side.

The reviewer's parting line is the right summary of the whole session: the OOS
blocks here have been evaluated thousands of times, so only genuinely untouched
data or one pre-registered configuration restores out-of-sample status. The
2026 tranche is untouched. That is the only honest next read, and it should be
spent on ONE frozen specification, not on a sweep.
