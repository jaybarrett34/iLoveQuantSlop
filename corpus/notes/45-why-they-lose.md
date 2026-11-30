# 45. The academic baseline — and our own data reproducing it

2026-09-06. Collected while backtesting the "guru strategy" families, because
the results only mean something against a baseline.

## 45.1 What the large-sample studies found

**Barber, Lee, Liu & Odean — Taiwan, 1992-2006, the entire market's day
traders:**

```
gross of fees   -7 basis points per day
net of fees   -23.9 basis points per day
```

**Read those two numbers together.** Before costs, day traders were roughly
flat — slightly negative, essentially noise. **Almost the entire loss is
transaction costs.** About 5% were profitable gross; ~1% were predictably
profitable net.

**Chague, De-Losso & Giovannetti — Brazil, equity futures:** of individuals
who persisted **300+ days, 97% lost money.** 1.1% earned more than the
Brazilian minimum wage; 0.5% more than a bank teller's starting salary.

**And the finding that matters most:** across both studies, *no evidence of
learning*. Traders did not improve with experience. The persistent ones
simply kept losing, and 93% had quit within five years.

## 45.2 Our own three measurements reproduce this precisely

This project has now measured the gross/net split three separate ways,
without setting out to:

| measurement | gross edge | cost | net |
|---|---|---|---|
| microscalp sweep, 81 configs (research/39-order-flow-and-the-reversal-thread.md §39.5) | +$0.29 | $3.22 | **-$2.93** |
| FVG family, 24 configs (research/40-fair-value-gaps.md) | ~$0.00 | $3.22 | **-$3.22** |
| user's own 182 scalps (research/39-order-flow-and-the-reversal-thread.md) | ~0 | $3.22 | **t = -2.15** |

Every one lands in the same place: **gross edge indistinguishable from zero,
net loss almost exactly equal to the transaction cost.** That is the Taiwan
result, on a different instrument, in a different decade, measured
independently.

It also explains why frequency is the dominant variable (research/38-studying-the-losses.md): if gross
edge is ~0 and each round turn costs a fixed $3.22, then P&L is simply
`-3.22 x trades`. Forty trades a day is -$128/day. That is not a strategy
problem, it is arithmetic.

## 45.3 What this does and does not say about the guru families

**Does not say** they are all worthless. arXiv:1811.06766 tested 21,000
technical rules with False Discovery Rate control and concluded technical
analysis "still has short-term value in advanced, emerging and frontier
markets." But note the three gaps between that paper and our situation: it
tests **cross-sectional index portfolios** (research/03-modeling-approaches.md §3.1 established these
are structurally easier than single-instrument direction), it relies on
**frequent rebalancing**, and it **does not address transaction costs** —
which is precisely the term that dominates every measurement above.

**Does say** that the prior for any given retail strategy should be: gross
edge near zero, and the cost term decides the outcome. Which means the bar a
strategy must clear is not "is it positive" but "is it positive by more than
$3.22 per round turn, reliably, out of sample."

## 45.4 The reframe for what we are doing

The interesting question is no longer "which guru strategy wins."
The evidence says the honest questions are:

1. **Which are reliably NEGATIVE?** A strategy that loses significantly is a
   real finding — it means a large population is systematically wrong in a
   measurable direction. FVG-retracement at t=-7.86 (research/40-fair-value-gaps.md) is the first
   one we have found, and it is far more statistically solid than anything
   positive in this project.
2. **Is there any effect large enough to clear $3.22?** Most will not be, and
   that is not a failure of the test.
3. **Where does the magnitude relationship help?** research/36-volume-decomposed-and-the-news-filter.md found volume
   predicts move SIZE monotonically and robustly. That feeds sizing, which
   research/38-studying-the-losses.md showed is the only lever that survives the frequency/deadline
   trade-off.

## 45.5 The uncomfortable line

*"No evidence of learning. Traders did not improve over time."*

That is the finding to keep in view. This project has spent a month building
apparatus precisely so that improvement can be **measured** rather than felt
— pre-registered thresholds, zero-edge controls, noise ceilings, out-of-sample
holdouts. Those exist because the base rate says intuition about one's own
improvement is unreliable, and the studies above are what that base rate
looks like at scale.

Sources: Barber, Lee, Liu & Odean (Taiwan); Chague, De-Losso & Giovannetti
(Brazil); arXiv:1811.06766 (FDR-controlled technical rules).
