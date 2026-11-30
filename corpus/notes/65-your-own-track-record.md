# 65. What your own track record costs you

2026-09-08 ~06:00 CT. From the drawdown-constrained betting literature.

## 65.1 Why the Kelly family does not apply, and what does

Grossman & Zhou (1993), risk-constrained Kelly (arXiv:1603.06183), Kelly with
a stop-loss (arXiv:1311.2550) all presume a **known** edge and ask how much to
bet given a drawdown constraint. At zero edge every one of them says bet
nothing, so none binds here.

The thread that does bind is **parameter uncertainty** — the Bayesian
Grossman-Zhou extension (SSRN 6942459) reports survival improving 11pp under
"cold-start" conditions, i.e. when the edge must be estimated rather than
assumed. Our case is the sharp version of that: the true edge is exactly
zero, and a trader estimates it from their own recent results.

This is not an academic construction. It is what every trader actually does,
and it is what the user did on 2026-09-06 after a $328 winning day.

## 65.2 The test

143,712 explore trades, $120/$240 bracket, true mean **-$2.42** (the cost,
nothing else), 3 per session, sd $123. The trader sizes up in proportion to
the edge they infer from their trailing N trades, floored at 1 lot and capped
at 4. Everything else — bracket, frequency, rules — held identical.

```
  track record   avg lots    median      ruin
ignores it (1)       1.00     -$159      3.6%
       last 10       1.52     -$611     11.4%
       last 20       1.28     -$419      4.3%
       last 50       1.03     -$165      3.5%
      last 100       1.00     -$159      3.6%
      last 200       1.00     -$159      3.6%
```

## 65.3 The result

**Sizing on your last 10 trades triples your ruin — 3.6% to 11.4% — and
quadruples your median loss, with a true edge of exactly zero.**

There is nothing to learn from those ten trades. The mechanism is entirely
one-way: a short window occasionally shows a hot streak that is pure variance,
the trader reads it as edge, sizes to 1.5 lots average, and the enlarged
position meets the same zero-edge distribution with less cushion. The
estimator has no upside because there is no edge to find — only the false
positives are actionable.

**The damage disappears by about 50 trades.** At N=50 the estimate is precise
enough to correctly conclude there is no edge, and sizing collapses back to
1.00 lots. So the number worth remembering is a threshold:

> **Below roughly 50 trades, your own record is not evidence. It is a source
> of harm, and acting on it costs about 8 percentage points of ruin.**

## 65.4 Where this sits

research/60-the-option.md §60.9 put the cost of general indiscipline at ~16x the disciplined
baseline, from the industry's $4,270 average spend against this model's $265.
This isolates one specific component of that and prices it: **overconfidence
from a short record is worth 7.8pp of ruin on its own.**

It also explains something the survival work could not. research/54-not-losing.md found size is
the most violent lever and that going 1 -> 2 contracts multiplies ruin ~19x.
It never explained *why* anyone would. This is why: they had a good week.

Trials: 6 window lengths. Ledger ~13,652.
