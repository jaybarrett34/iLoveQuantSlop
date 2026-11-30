# 28. The Search Is Exhausted — a clean null

241 fitted variants on explore-only data, plus **909 null-calibration
evaluations** that select nothing but define the ceiling. Project ledger ~3,440.

## 28.1 Verdict: nothing clears the bar

| | Full data (contaminated) | Explore only |
|---|---|---|
| base | t 2.71 | **t 2.55** |
| exclude 11:00–12:59 | t 3.19 (+0.48) | **t 2.80 (+0.25)** |

**About half the lunch-exclusion gain came from the swept 2025 tranches.**

And the afternoon bucket **splits** on clean data: 13:00–13:59 is t=+2.48
(n=494), 14:00–14:55 is t=+0.49 (n=578). It was never one live bucket.

## 28.2 The strongest cell, and why it fails

`lookback=7, thr=1.5, hold=12, exclude lunch` — n=1,191, net +6.71, **t=3.65**,
4/4 years positive, survives 3 ticks of slippage.

It is a **spike in three dimensions at once**:

```
lookback  6→7→8→9→10 :  2.96 / 3.65 / 3.40 / 3.60 / 2.33
threshold 1.4→1.5→1.6:  2.27 / 3.65 / 3.10
hold      10→12→14   :  1.24 / 3.65 / 2.95
```

Hold 10 and hold 12 share most of their trades and differ by t = 2.41. The
lookback hump exists **only** in combination with the lunch exclusion — the
all-hours sweep is flat at ~2.5. A post-hoc two-way interaction sitting on
three knife-edges.

## 28.3 🎯 The best methodology this project has produced

Rather than trusting the analytic ceiling, the agent built an **empirical**
one: the trade set is fixed by the volume gate, so it **randomised each trade's
sign** and took max-t across the 909-cell grid it actually searched.

| Selection space | cost-inclusive p95 | zero-centered p95 |
|---|---|---|
| 909 (this session) | 3.35 | 3.86 |
| **~3,400 (project ledger)** | **3.72** | **4.04** |

**t=3.65 is below p95 under both conventions.**

And the validation that matters most: **the analytic `expected_max_sharpe`
matched the empirical result to two decimals (3.23 vs 3.23).** Cell overlap and
fat tails roughly cancel. Every deflation calculation in this project rested on
that formula being approximately right — it now has an empirical check, and it
passed.

## 28.4 Two constraints worth carrying forward

**1. The direction rule carries no measurable information.** Eight different
direction anchors on the *identical* 1,387 trades span t = 2.27–3.29. But a
paired test of the best (day-open direction, t=3.29) against the baseline gives
**+1.23 pts, t=+0.63**. **Any direction-rule "improvement" inside ±1.0 t is
unmeasurable on this sample.** That kills a whole class of future refinements
before they are attempted.

**2. Nothing is non-redundant with the volume filter.** Twenty orthogonal gates
— day-of-week, gap sign, prior-day range, position in day's range, trend
alignment, volatility regime — none survives a paired or matched test.

The matched benchmark is clean though: no-filter momentum with lunch excluded is
**t = −0.17**, so the volume filter genuinely adds on top of the hours
restriction. The filter is doing work; nothing else is.

Positive control (a signal peeking at the exit bar) scores **t = +34.5** — the
evaluator can see an edge when one exists.

## 28.5 A bug flagged, not fixed

`sh_lab.evaluate(flatten_et=...)` is **inert** whenever the nominal exit crosses
the session boundary: the same-date rejection runs *before* the walk-back, so
`hold=78, flatten_et=15:55` yields n=0 rather than flattening. "Hold up to N bars
or flatten at T, whichever comes first" cannot currently be measured for any
session-spanning N. Left alone deliberately — another agent was editing the file.

## 28.6 Where this leaves the project

**The search is exhausted.** ~3,440 trials across every family, horizon, filter
and objective this project could construct. Nothing on clean data clears an
honestly-deflated ceiling.

What remains is **not** another search. It is a single empirical question:
does the surviving candidate work forward, on data nobody has ever looked at?

There is exactly one instrument for that — the sealed 2026 holdout, 53 sessions,
sha256 `ff9cab292daf37dd`. It can only **refute**, never establish. But at
~3,440 trials, refutation is the only information left worth having.
