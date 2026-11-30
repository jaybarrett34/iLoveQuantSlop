# 21. Short Horizons — the regime we never searched

> # 🛑 CONTAMINATED — every number below spans explore + validate + vault.
> `short_horizon.bars()` had no tranche filter (`research/26-audit-critical.md` C1), and this note
> also predates the clock-artifact fix (`research/22-adversarial-adjudication.md` §22.1). Re-derived honestly
> in **`research/27-tranche-correction.md` §27.2**: explore only, clean history, **n = 1,387, net +4.31,
> t = +2.55**. §21.2's "all five years positive" is 4/4 explore years, and its
> "**strongest in 2024–25 rather than decaying**" argument is **RETRACTED** —
> it was reading 2025, which was swept. On explore the profile is
> 2022-concentrated, the same signature as every dead candidate.
> §21.3's "first earned validate-tranche candidate" is false; validate was
> already spent when this was written.

Prompted by a good objection: *"not anything in local, short-term variance
found at all?"* The honest answer was **no — we never looked.** All 2,302 prior
trials predicted a single 5.5-hour move once per day.

## 21.1 Why short horizons are a better-posed question

| Hold | Trades available | sd(move) | friction / sd | Detection floor |
|---|---|---|---|---|
| 5 min | 97,699 | 21.4 | 4.03% | **0.205** |
| 15 min | 31,707 | 36.9 | 2.33% | **0.622** |
| 30 min | 15,209 | 51.4 | 1.67% | 1.249 |
| 1 hour | 6,960 | 71.3 | 1.21% | 2.563 |
| 5.5 hours | 225 | 173.4 | 0.50% | **34.681** |

Friction is **fixed at 0.86 pts** regardless of hold, so the two forces pull
opposite ways: shorter holds give vastly more samples (detection floor
collapses) but a far worse cost hurdle as a share of the move.

**The question inverts.** At daily horizon: *"is there an edge big enough to
detect?"* — the floor was 17.3 pts/day, over 4× the index's entire drift, so
anything modest was invisible. At 5–15 minutes the detection floor sits
**below** the profitability threshold, so a null becomes real evidence of
absence rather than absence of evidence.

## 21.2 Result: one survivor out of 56

**High-volume momentum, 60-minute hold.** When a 5-min bar's volume exceeds
1.5× its trailing 12-bar average, follow that bar's direction for 12 bars.

```
non-overlapping n = 3,042    net +4.22 pts/trade    t = +2.73
```

### The overlap problem, caught and fixed

Stepping one bar at a time with a 12-bar hold means consecutive trades share 11
of 12 bars — heavily autocorrelated returns and an inflated t. Enforcing
**non-overlap** dropped n from 9,051 to 3,042 but the mean *rose* (+2.72 →
+4.22), so t held at 2.73. The filter is sparse enough that overlap was not
fatal. Worth flagging as a standard trap that would have inflated a denser
signal badly.

### What supports it

- **All five years positive**, and — uniquely in this project — **strongest in
  2024–25** rather than decaying to zero. Every other candidate concentrated in
  2022 and died. That is not the signature of a mined artifact.
- Survived the overlap correction essentially unchanged.
- Volume threshold shows a **plateau** (1.2 / 1.3 / 1.5 → t 2.33 / 2.49 / 2.77),
  not a spike.
- Plausible mechanism: volume confirms genuine information arrival.

### What weakens it

- The **holding gradient peaks at exactly 12 bars** (1.11 / 1.60 / **2.73** /
  1.54 / 0.73) — a spike in a swept grid, not a plateau. This is the single
  biggest concern.
- Per-year t-stats are individually weak: 1.14 / 1.26 / 0.49 / 2.09 / 1.14.
- **~54% of trades sit in the 09:00 ET hour**, so it leans heavily on the open.
- **Slippage is unmodelled and high-volume bars are exactly when it is worst.**
  The 0.86-pt friction is probably optimistic *here specifically*, which cuts
  directly into a +4.22 edge.

### Deflation

| Trial count charged | Ceiling | DSR | Verdict |
|---|---|---|---|
| 74 (this search alone) | t = 2.42 | **0.623** | above ceiling, not established |
| 200 | t = 2.77 | 0.486 | below |
| 2,376 (whole project) | t = 3.49 | 0.217 | below |

Charging it the project's full 2,302 prior trials is arguably too harsh — those
searched a *different question* (daily direction). Charging it nothing is too
lenient. Reasonable range is 74 to a few hundred, so it sits right at the edge.

## 21.3 Status

**The strongest candidate the project has produced, and the only one to clear
its own search's noise ceiling.** Still not established.

This is the **first earned validate-tranche candidate.** Before spending that
one clean read:

1. Model realistic slippage on high-volume bars — the most likely killer.
2. Test whether it survives excluding the 09:00 hour. If it is only an
   opening-auction effect, that is a much narrower claim.
3. Pre-register the exact spec (mult=1.5, hold=12, entry at bar close) so the
   validate test is one trial, not another sweep.

Do not skip step 1. A +4.22 pt edge with unmodelled slippage on the highest-
volume bars of the day is precisely where an apparent edge evaporates.
