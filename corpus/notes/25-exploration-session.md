# 25. Free Exploration — what I found poking around

> # 🛑 §25.1, §25.2, §25.3 and §25.6 are CONTAMINATED — they span explore +
> validate + vault (`research/26-audit-critical.md` C1). §25.6's lunch-exclusion refinement
> (1,236 / +6.88 / **t 3.19**) is **n = 1,008 / +5.79 / t = +2.80** on explore
> only, against a 649-trial ceiling of 3.13 — it does not clear (`research/27-tranche-correction.md`
> §27.4). It is still the best variant found. §25.4, §25.5 and §25.7 are
> methodological/API and are unaffected.

Timeboxed session. Three agents deployed (notes audit, XFA-phase optimisation,
multi-instrument) plus solo testing of things nobody had asked.

## 25.1 Exiting on an opposing signal DESTROYS the edge

We always hold a fixed 12 bars. Obvious question nobody asked: what if an
opposing signal fires first — should you flip or flatten?

| Exit rule | n | net | t |
|---|---|---|---|
| **fixed 12 bars** | 1,729 | **+4.78** | **+2.71** |
| exit on opposing signal | 2,310 | **−0.14** | **−0.11** |

**1,027 early exits, and the edge goes to zero.** Cutting winners short kills
it entirely. This corroborates `20` §20.4a (path-dependent exits all screened
worse) from a completely different direction — and it is a *much* sharper
result than the earlier stop/target grid, because the "signal" prompting the
early exit is the same one we trust for entries.

Whatever this effect is, **it needs the full hold to express itself.**

## 25.2 Signals cluster and mildly self-correlate

- Median gap between consecutive same-day signals: **3 bars** (15 min)
- Consecutive same-day signals agree in direction **55.1%** of the time
  (50% = no autocorrelation)

Mild but non-zero persistence in signal *direction*. Not obviously tradeable —
and §25.1 says acting on the disagreements is actively harmful.

## 25.3 A false positive I caught with a 30-second test

**What I saw:** rest-of-day P&L after a *winning* first trade **+22.90**, after
a *losing* first trade **−3.75**. Difference **t = +2.12**. Read as within-day
persistence → "stop trading after a loss."

**The shuffle test:** if within-day P&L is i.i.d., shuffling each day's trades
should destroy the effect. It didn't.

```
observed gain from the rule   +0.22 pts/session
shuffled gain, median         +0.52
observed sits at the 31st percentile of shuffled
```

**There is no persistence.** The apparent effect was the mechanical consequence
of stopping early — truncating bad days — not information. My first read was
wrong.

### What the rule actually does, and why it still fails

| | none | stop after first loss |
|---|---|---|
| mean/session | +7.32 | +7.54 |
| sd | 92.2 | **84.1** |
| t | 2.67 | **3.01** |
| P(day < −$500) | 0.1% | **0.0%** |
| trades/session | 1.53 | **1.27** |

Real variance reduction — same mean, 9% less spread, better t. But tested
against the objective that pays:

| Policy | P(pass) | P(paid) | EV |
|---|---|---|---|
| 1ct, no stop rule | 25.4% | 21.2% | **$79** |
| 1ct, stop after first loss | 20.8% | 17.6% | $71 |
| 3ct, no stop rule | 51.9% | 45.8% | **$336** |
| 3ct, stop after first loss | 48.5% | 41.6% | $323 |

**The variance reduction does not pay for the 17% of trades it forgoes.** The
clock punishes it, exactly as `14` §14.2 predicts for any timid policy.

Filed as a negative result — and as a standing reminder that **a t-stat of
+2.12 on a conditional split can be pure accounting.** The shuffle test cost
thirty seconds and prevented a wrong conclusion that would have looked
attractive (better t! lower variance! fewer bad days!).

## 25.4 The methodological point

Three of today's five retractions came from the same shape of error: a
conditional statistic computed correctly and interpreted as information when it
was mechanics. The defences that actually work are cheap:

- **shuffle/permutation** — destroys the structure, keeps the accounting
- **matched benchmark** — always-long, matched-exposure, side-matched
- **placebo** — same filter, unrelated bar
- **positive control** — a deliberately-cheating signal should score absurdly

Every one of these takes under a minute and each has caught a real error in
this project. They are worth more than any additional search.

---

## 25.5 API contract verified — and it found a real gap

Prompted by a good question: *"would suck to lose all money on DLL if the POST
is just wrong."* Verified every field against `gateway.docs.projectx.com`:

| | Docs | Mine |
|---|---|---|
| Market order type | 2 | ✅ |
| **Buy side** | **0** | ✅ |
| **Sell side** | **1** | ✅ |
| Close endpoint | `/api/Position/closeContract` | ✅ |

All correct. Worth noting what an inverted `side` would have cost: the bot
would trade the **exact inverse** of the signal, which measures **t = −4.69**.
It would look like the strategy failing, not like a bug.

### The gap: `size` is unsigned

```json
{"id":6124, "type":1, "size":2, "averagePrice":1575.75}
```

`size` is quantity only; direction lives in `type`, whose enum is **not
documented** in the reference pages. `bot.py` was reading back `averagePrice`
and then trusting its *own intent* for direction. Startup reconciliation
handles stale positions; mid-run there was no check at all.

**Added:** halt on no-position-after-order, size mismatch, multiple open
positions, or a fill >50pts from reference. And it now logs `type` on every
fill so the enum is learned empirically from the first real trade.

Deliberate non-choice: I did **not** write code inferring direction from
`type`, because I don't know the mapping. Guessing would reintroduce exactly
the bug class this check exists to prevent.

## 25.6 🎯 The one real improvement found tonight

The multi-instrument agent, unable to test MES (no data), pivoted and found
something better inside MNQ. Time-of-day buckets:

| Bucket | n | net | t |
|---|---|---|---|
| 10:30–10:59 | 83 | +20.18 | +2.24 |
| **11:00–12:59** | **574** | **−0.49** | **−0.17** |
| 13:00–14:55 | 1,072 | +6.41 | +2.78 |

**33% of trades carry zero edge.** Excluding the lunch hours:

| Spec | n | net | t |
|---|---|---|---|
| all hours | 1,729 | +4.78 | +2.71 |
| **exclude 11:00–12:59** | **1,236** | **+6.88** | **+3.19** |

And against the objective that pays:

| Spec | P(pass) | P(paid) | EV |
|---|---|---|---|
| all hours, 1ct | 25.4% | 21.2% | $79 |
| **lunch-excluded, 1ct** | 25.8% | 20.8% | **$93** |
| all hours, 3ct | 51.9% | 45.8% | $336 |
| **lunch-excluded, 3ct** | **57.5%** | **51.9%** | **$355** |

**This is the only filter tonight that did not lose to the clock** — because
it removes trades with *zero* edge rather than trades with edge. Every other
refinement (stop-after-loss, first-burst-only, burst magnitude, ~10 more) cut
profitable trades and the clock punished it.

### Honest caveats

- **Post-hoc.** The buckets were found by slicing and looking. Not
  pre-registered.
- **t=3.19 clears ceilings up to ~200 trials (DSR 0.68) but is BELOW the full
  3,200-trial ledger ceiling of 3.57** (DSR 0.33). It is better than the base
  spec, not established.
- Arguing it is not pure mining: the lunch lull is *mechanistically expected*
  and the U-shape was documented in `02` §2.1 long before any of this. The
  shape is a smooth hump around 11–12, not an isolated spike.
- Arguing caution: post-hoc is post-hoc, and the honest trial count for
  "which hours to exclude" exceeds the handful of cells printed.

**Not folded into `STRATEGY_SPEC.md`.** It is a candidate refinement, and
changing a frozen spec on a post-hoc finding the night before going live is
precisely the mistake this project exists to avoid.

## 25.7 Diversification: answered without the data

The agent could not fetch MES (credits exhausted) and **said so rather than
fabricating**. It then answered the question analytically, and the key insight
is counterintuitive:

> **The relevant correlation is not the 0.90 of index returns.** For two
> instruments to be redundant, the *signal* must also fire on the same bar and
> pick the same side. Simulated ρ(daily P&L) ≈ **0.24–0.58**.

At 0.90 return correlation, signal bars coincide only 21–63% of the time.

Also: **MES is relatively more expensive**, counterintuitively. Its 0.25-point
tick is 0.51 bps of notional vs MNQ's 0.15 bps — one MES tick costs **3.4×
more in relative terms.** MES retains ~52% of MNQ's per-trade Sharpe at 1
tick/side and is dead by 1.5–2 ticks.

**Verdict: buying MES data is worth ~$10 for REPLICATION, not diversification.**
At ρ=0.39, t_MES ≥ 2.44 would push the combined statistic above the project's
3,180-trial ceiling — which MNQ alone at 3.52 does not clear. Conversely
t_MES ≈ 0 gives combined 2.11 and effectively kills the candidate. **A test
that can either establish or kill is worth the money.**

⚠️ **But it cannot detect a shared-pipeline artifact.** MES would go through the
same loader, the same back-adjustment and the same evaluator, replicating any
pipeline bug at ρ=1. This project has already found three silent pipeline bugs
and one evaluator bug that faked an entire result. **Out-of-instrument is not
out-of-sample, and it is not a substitute for the validate tranche.**

### And a striking within-MNQ fact

Cross-bucket daily P&L correlation is **+0.016**. The single MNQ stream is
*already* a diversified portfolio of near-independent sub-streams — which is
why adding a second instrument at ρ≈0.24–0.58 buys so little.
