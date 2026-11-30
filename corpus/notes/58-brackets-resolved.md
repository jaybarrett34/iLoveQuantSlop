# 58. The sub-$80 bracket question, answered

> **CORRECTION 2026-09-08 (research/64-periodicity.md §64.8):** the figures below originally
> included 2025, i.e. the spent validate/vault tranches, because
> `bracket_1m.py` bypassed the loader's explore default. Re-run on 998
> explore-only sessions: $120/$240 remains the optimum at **3.8%** (was
> 4.5%), the sub-$40 cliff and the full ordering are unchanged. No
> conclusion moves.

2026-09-08 ~00:15 CT. research/54-not-losing.md s54.10 measured bracket geometry on 5-minute
bars and stated its own limit honestly:

> Any conclusion about a stop under ~$80 from 5-minute bars is an artifact of
> the tie convention, not a finding.

```
scoring ties stop-first vs target-first, 5-MINUTE bars
  stop $20 / target $40    ruin 95.3%  vs   7.5%     UNRESOLVED
  stop $80 / target $160   ruin  8.6%  vs   8.9%     resolved
```

That gap is not academic. The account has **$154.58 of room**, so the only
brackets it can physically use are the ones the data could not resolve. The
note called for the 1-second depth data. It did not need it -- the answer was
already in `data/mnq_history_full.json`: **1,768,689 one-minute bars over
1,292 trading days**, sitting unused because every bracket result in the
project had been built on the 5-minute series.

## 58.1 At one minute, the ambiguity collapses

A 1-minute bar spans roughly a fifth of a 5-minute bar's range, so the
fraction of bars containing BOTH barriers falls away. 1,245 RTH sessions,
485,550 one-minute bars, days filtered to their dominant contract so no path
crosses a roll:

```
  stop   targ     ties   tie %   mean$ stop-first   mean$ targ-first     gap
$   20 $   40    1,334   0.69%          -3.501            -3.089      -0.412
$   30 $   60      402   0.21%          -3.627            -3.441      -0.186
$   40 $   80      154   0.08%          -3.629            -3.534      -0.095
$   80 $  160       56   0.03%          -3.117            -3.048      -0.069
$  120 $  240       17   0.01%          -2.905            -2.873      -0.032
```

**0.69% ambiguous at a $20 stop, and the convention moves mean P&L by $0.41 a
trade.** On 5-minute bars the same convention moved the verdict from 7.5% ruin
to 95.3%. The question is now answerable.

Note every mean sits between -$2.87 and -$3.63 -- the cost, and nothing else.
Zero edge reappears here for free, on a dataset and a resolution that none of
the earlier nulls used.

## 58.2 The resolved table

1 contract, 20 days, $500 DLL, $2,000 MLL, ties scored stop-first:

```
  stop   targ   R:R   drag   win%   mean$   min held  tr/day   median    ruin
$   20 $   40   2.0   16%  33.0%   -3.50        7.7      50  -$2,009   96.8%
$   20 $   20   1.0   16%  48.7%   -3.71        4.2      93  -$2,009  100.0%
$   30 $   60   2.0   11%  33.5%   -3.60       15.8      24  -$1,874   48.4%
$   40 $   80   2.0    8%  34.4%   -3.58       25.8      15  -$1,129   23.1%
$   40 $   40   1.0    8%  49.7%   -3.34       14.4      27  -$2,000   50.6%
$   60 $  120   2.0    5%  36.5%   -3.37       47.8       8    -$582   10.3%
$   80 $  160   2.0    4%  38.8%   -3.09       68.8       5    -$368    5.9%
$  120 $  240   2.0    3%  42.5%   -2.59      101.9       3    -$193    4.5%
$  160 $  320   2.0    2%  44.8%   -2.70      123.4       3    -$193    8.2%
```

**Tight brackets really are catastrophic.** The 5-minute headline was right in
direction and indefensible from its data; it is defensible now. A $20 stop
resolves in 7.7 minutes, so it trades 50 times a session, pays 16% of
everything risked in cost, and ruins 96.8% of accounts in a month at zero edge.
A $20/$20 bracket ruins **100%**.

**The win-rate trap survives the better data.** $40/$40 wins 49.7% of trades
and ruins 50.6% of accounts; $40/$80 wins 34.4% and ruins 23.1%. Twice the
win rate, twice the deaths.

## 58.3 The optimum replicates

**$120 stop / $240 target, 4.5% ruin** -- against research/54-not-losing.md's **5.3%** from
5-minute bars on 1,032 sessions. Different resolution, different span (1,245
sessions), different tie behaviour, same answer to within 0.8pp.

That is the first clean replication of a positive recommendation in this
project. Everything else that replicated was a null.

In MNQ terms: **a 60-point stop and a 120-point target**, about 3 trades a
session, expected cost of roughly $193 over a month at zero edge.

## 58.4 What it says about the account

$154.58 of room can only carry a bracket under ~$150 at one contract. The
resolved table says the usable band is narrow and its edges are cliffs:

```
$120/$240   4.5% ruin    fits, and is the optimum
$ 80/$160   5.9%         fits
$ 60/$120  10.3%         fits
$ 40/$ 80  23.1%         fits, and is four times worse than the optimum
$ 20/$ 40  96.8%         fits, and is fatal
```

The bracket the account can afford is also the best one available. That is
luck, not design -- and it is worth saying that the $120/$240 recommendation
in research/54-not-losing.md was made from data that could not have justified it below $80.
It happens to have been right.

## 58.5 The ATR sizing result, re-tested properly

research/56-machine-learning.md s56.3 found conditional sizing worth ~6pp of ruin and found that one
raw number beat two 30-feature ensembles at it. That test ran on 5-minute bars
with a 12-bar hold and **no bracket** -- i.e. on exactly the geometry s58.1
just showed 5-minute bars misresolve. Re-run at 1-minute resolution with the
measured-optimal bracket, sizing calibrated to identical average exposure:

```
BRACKET $120/$240, 179,280 trades, 3/day, avg 2.00 contracts
                 flat        31.2% ruin    median -$401
            1 / ATR30        26.7%                -$294
          1 / range30        28.8%                -$315

BRACKET $80/$160, 5/day
                 flat        36.2%                -$748
            1 / ATR30        34.3%                -$600
          1 / range30        35.3%                -$646
```

**It survives, and it is smaller than reported: 4.5pp, not 5.8pp**, at the
optimal bracket -- and only 1.9pp at $80/$160. ATR beats raw range at both,
which agrees with research/47-the-guru-sweep.md s47.4 ("size on range, not volume") and with
research/56-machine-learning.md's finding that ATR beats the ensembles.

So the one positive recommendation this project has now holds across two
resolutions, two datasets, with and without a bracket -- at a smaller
magnitude than the first measurement claimed. That is the normal fate of a
real effect measured better, and the opposite of what happened to H8, the
clock, and the MAE model.

---

## 58.9 CORRECTION (research/87-geometry-is-frequency.md, 2026-09-08 21:40 CT)

The ruin column in §58.2 and everywhere downstream is computed by
`bracket_1m.ruin`, which sets trades-per-day as `390 / mean_hold`. **A wider
target therefore silently buys fewer trades per day**, and the ruin ordering
in that table is partly a frequency effect rather than a property of the
ratio.

Holding trades-per-day constant at 20, the ordering **reverses**:

```
$40 stop fixed        native tpd    ruin @ native    ruin @ 20/day
  1:1                        25            42.5%            25.1%
  1.5:1                      17            24.1%            34.7%
  2:1                        14            18.2%            39.1%
  3:1                        10            10.6%            41.2%
```

A 3:1 wins 25% of the time, so its losing streaks are longer and break a fixed
floor sooner. **The table's numbers remain correct for a trader who waits for
each position to resolve** — that trader's frequency really does fall as the
target widens. The table's *interpretation* was wrong, and the wrong
interpretation is actively dangerous: adopting 3:1 while holding trade count
constant makes ruin worse.

**Not affected:** the contract-count comparison (research/68-reconciliation.md, chart 4). Varying
size does not change hold length, so `tpd` is identical across 1-4 contracts
(verified: tpd=3 at every size). The x8.2 size finding stands.
