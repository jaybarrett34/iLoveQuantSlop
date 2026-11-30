# 29. The Holdout — opened once, spent, and what it says

The sealed 2026 tranche (sha256 `ff9cab292daf37dd`) was opened against a spec
frozen in writing beforehand, with pass/fail criteria pre-registered in
`results/holdout_preregistration.json`. It is now **SPENT** and cannot be reused.

## 29.1 The result

```
n            36           (expected ~73 — HALF)
mean        +15.93 pts    (explore: +4.31 — 3.7x larger)
sd           63.9         (explore: 63.0 — matches)
t            +1.50
win rate     50.0%
95% CI      [-4.9, +36.8]
```

## 29.2 🛑 My scoring code did not implement my own pre-registration

I wrote, before opening:

> **INCONCLUSIVE** — mean ≥ 0 but t between −1.0 and 0, **or n < 40**
> → treat as REFUTED for decision purposes, because the burden is on the
> candidate.

**n = 36.** The verdict code checked `m > 0` *before* checking `n < 40` and
printed **CONSISTENT**.

**It failed in the direction that flatters the candidate** — the single
highest-risk moment in this project for self-deception, and it happened at
exactly the point the pre-registration existed to protect.

Corrected by hand against the written text. **The pre-registered reading is
INCONCLUSIVE → treat as REFUTED for decision purposes.**

The pre-registration did its job. The code implementing it did not. That
distinction is worth more than the result.

## 29.3 The numbers argue for caution regardless

- **+15.93 is 3.7× the in-sample mean.** A result far *larger* than expected on
  a quarter of the expected sample is what noise looks like, not what an edge
  looks like. If the true mean were +4.31, drawing +15.93 on n=36 is roughly a
  1-in-9 event. Unremarkable.
- **The 95% CI is [−4.9, +36.8].** It excludes nothing useful.
- **t = +1.50** — below any threshold that would mean anything, and far below
  the ~3.7 empirical ceiling from `28` §28.3.
- **50.0% win rate** — no directional edge, exactly as `22` §22.3 predicted.
- **36 trades from 44 usable sessions**, not 53. The hold-completion guard and
  short sessions cut the sample roughly in half versus projection.

## 29.4 What it does and does not tell us

**It did not refute.** A strongly negative holdout would have ended this
cleanly, and that was the outcome with real decision value. It didn't happen.

**It did not establish.** It never could — `29`'s own pre-registration computed
**14% power** to detect the expected effect. That was stated before looking, not
after.

So the honest summary is: **no information either way**, which is what an
underpowered test usually produces. The candidate stands where `28` left it —
positive on explore at t=2.55, below every honestly-deflated ceiling, and now
also positive-but-meaningless on 36 out-of-sample trades.

## 29.5 The state of the project, plainly

**Established:** nothing. ~3,440 trials, six families, four horizons, three
objectives. No edge clears an honest ceiling.

**Refuted:** nothing either. The candidate has survived every attack without
ever clearing the bar.

**Working:** the apparatus. Data pipeline, purged validation, deflation
(now empirically validated), matched benchmarks, shuffle tests, an evaluator
that catches its own look-ahead, a rule engine tested against all eight Topstep
rules, and a bot whose trade universe provably matches what was backtested.

**What is left is not another search.** ~3,440 trials is well past the point of
diminishing returns, and `28` §28.4 established that direction-rule refinements
inside ±1.0 t are unmeasurable on this sample anyway.

The only untapped source of information is **live fill quality** — the one
number that cannot be recovered from history at any sample size, that decides
whether a t≈2.5 effect is tradeable, and that costs ~$133 to measure
(`23` §23.4).

That was the plan before this session's audit, and it survives the audit intact.
It is the honest next step, with the honest framing: **not because we believe the
edge is real, but because slippage is the last unknown and it is cheap.**
