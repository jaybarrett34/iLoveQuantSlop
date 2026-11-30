# 20. The Ceiling — and Why the Search Space Is Smaller Than It Looked

## 20.1 🎯 At zero edge, pass probability cannot exceed 33.3%

The sizing agent (458 variants) surfaced the bound that governs everything:

> For a driftless random walk starting distance **a** from the lower barrier and
> **b** from the upper, P(hit upper first) = **a / (a + b)**.
>
> $25K Static: a = $1,000 (room to floor), b = $2,000 (to target)
> **P(pass) = 1000 / 3000 = 33.3%**

**No sizing policy, no exit rule, no bet-sizing cleverness can beat 33.3% without
a directional edge.** Optional stopping is a theorem, not a heuristic. Size and
exits only move you *within* that ceiling by reducing leakage.

This retroactively explains every result in `18`, `19` and this round:

- The zero-edge baseline of ~27–29% is already **81–87% of the theoretical max**.
- The entire sizing + exit search space is worth **at most ~5pp**.
- Anything reported *above* 33.3% at zero edge is in-sample drift or noise-mining,
  by definition.

## 20.2 Which is exactly what happened

The agent's best cell — flat 2 contracts, 60pt stop / 200pt target — scored
**34.3%**, above the theoretical ceiling. It correctly refused to claim it, and
diagnosed why: the exit grid is **not drift-neutral on a fair coin**.

| Exit cell | Fair-coin drift |
|---|---|
| 60 / 200 | **+2.08 pts/day** |
| 60 / 300 | +3.51 |
| none / 100 | −3.33 |

A t ≈ 1.5–2.0 in-sample effect across 30 cells — noise-mined. **The exit grid was
selecting drift, not managing risk.** That is a subtle trap and the agent caught
it unprompted.

## 20.3 What sizing is actually worth

Controlled for the exit, holding the bed fixed:

| Bed | Flat | Best dynamic | Gain |
|---|---|---|---|
| zero-drift `{}` | flat-1 26.90% | urgency sizing 28.47% | **+1.6pp** |
| 80/100 | flat-3 29.33% | precision-landing 31.30% | **+2.0pp** |

**+1.6 to +2.5 points** — inside the winner's-curse band for 458 variants
(SE ±0.84%). The agent was stopped before its confirmation sweep, so nothing is
confirmed.

**Ruin never improved.** Every variant that raised pass also raised ruin
(64% → 67–69%). No free lunch.

### The only two real levers

The sizer never sees the coin's side, so it cannot create drift. It can only
reduce two leakage terms:

1. **Expiry** — urgency sizing cuts expiry 8.6% → 2.6%, worth +1.6pp
2. **Target overshoot** — precision-landing, worth +1–2pp

Both are the size of the search noise.

### Why room-proportional sizing fails

`realise()` returns exactly `−kill_pts` on a floor breach, so there is **no floor
overshoot to avoid**. Sizing down near the floor protects against something the
simulator cannot express. Worth noting as a *model* limitation — in reality you
*would* overshoot the floor on a gap, and that asymmetry might make
room-proportional sizing genuinely valuable. Untested.

## 20.4 Corrected: the long-side lead is real (and I got this wrong twice)

`aggregate_results.full_report()` drew its matched-exposure benchmark with
**random sides**, giving it ~zero drift. A long-only signal on an index that
doubled beats that trivially — the same beta problem in a new disguise. Proof:
"LONG every day", which has zero selection skill by construction, also scored
1.000 against it.

Corrected benchmark — random days, **all long** — holds the long bias constant
and isolates day selection:

| Signal | n | mean | t vs all-long | pctile |
|---|---|---|---|---|
| LONG after ≥2 down days | 199 | +22.95 | +1.75 | 0.972 |
| LONG after ≥3 down days | 81 | +54.14 | **+2.60** | 0.999 |
| **LONG every day** (control) | 998 | +3.64 | 0.00 | **0.500** ✅ |

The control scoring exactly 0.500 proves the corrected benchmark works.

I then wrote "sit near the middle" into a script conclusion — **also wrong**, and
contradicted by the very numbers above it. Buying after consecutive down days
does show real excess over unconditional long exposure.

**But it does not survive deflation:** at 570 trials the noise ceiling on n=199
is t = 3.10, and the DSR is **0.076** — "likely selection bias".

**It is the first thing in the project to survive a properly specified benchmark.
It is a LEAD, not a finding.** n=81 for the ≥3 variant is thin, it is one
tranche, and it has never been tested on validate.

## 20.4a The ceiling as a lie detector

Two more agents reported. The 33.3% bound sorts their results instantly:

| Agent | Variants | Best | vs ceiling | Read |
|---|---|---|---|---|
| Exits | **1,100** | 2ct stop60/target200 = **34.3%** | **ABOVE** | drift — cannot be real at zero edge |
| Timing | 82 | 09:35→15:55 1ct = **29.7%** | below | legitimate |

**The exit agent's 34.3% is impossible at zero edge.** It flagged this itself:
its exit grid is not drift-neutral on a fair coin (60/200 = +2.08 pts/day), so
the grid was selecting in-sample drift. It correctly refused to claim the result
and called it "a screen, not a result."

It also did the best engineering of the round: extended `realise()` with
ATR-scaled stops, trailing, break-even, partials, time exits — and shipped
`tests/test_exit_extension.py` proving **bit-identical output against the old
implementation across 1,341,312 combinations.** Per-bar order preserved:
MLL on adverse wick → own stop → DLL → favourable → clock.

Its genuine finding, independent of the drift: **the baseline's weak point is
the target, not the stop.** 100 pts at 2ct is $400 — too small to compound to
$2,000 before the floor arrives. And everything path-dependent (trailing,
break-even, scale-outs) screened at or below a plain asymmetric fixed pair,
because they convert open risk into realised small losses and cut the right tail.

## 20.4b Timing: the inherited 10:30 entry was costing ~3.5pp

| Window | Pass (40k sims) | sd |
|---|---|---|
| **09:35 → 15:55** | **29.7%** [29.3, 30.2] | 187.0 |
| 10:30 → 15:55 | 26.2% [25.8, 26.6] | 156.6 |

Not a lucky cell: **pass% is monotone in window sd across the entire 16-point
entry gradient** (09:30 sd 192 → 29.5%; 15:00 sd 71 → 5.5%), and it holds in
both year halves (+1.5pp in 2021-22, +5.1pp in 2023-24).

Verification was the strongest of any agent: assertions in the view builder that
trip on the `research/16-null-gate-results.md` `<=` bug, a positive control (peeking signal scores
**100% pass, +114.5 pts/trade** vs the honest coin's 26.9%), and a regression
gate reproducing `combine_lab` bit-for-bit.

**Exits: later is monotonically better.** Every short hold fails, and fails
through *expiry* — a 30-minute hold expires 53–86% of the time.

**The friction asymmetry that explains it:** 0.86 pts is fixed regardless of
hold, so cost/sd scales inversely with window range. A 30-minute midday hold
faces a **~4× larger cost hurdle** (2.19% vs 0.55%). Doubling size doubles both
move and friction while *halving* points-to-the-floor; entering earlier raises
sd without raising friction and without moving the floor. **Early entry is free
variance; size is not.**

⚠️ **But it buys ruin** (66.2% vs 64.5%), EV/trade is unchanged at −0.86 pts, and
it moves mass out of expiry into *both* pass and ruin. Bold play, not value
creation. And the constant-friction assumption is weakest exactly where the
winner lives — 1 tick of slippage at 09:35 is optimistic on the thinnest book of
the day. **The true advantage is smaller than measured.**

**Verdict on the inherited choice: the exit was right, the entry was not.**
10:30 sat mid-gradient and cost ~3.5pp, silently paid by all 501 prior trials.
It was defensible for the paper's purpose (twelve bars of first-hour context for
Gao et al.'s momentum definition) — just never checked against this objective.

## 20.4c My lead is DEAD — and a third benchmark flaw

The long-side agent (161 variants) corrected my correction. Two findings.

**First, my fixed benchmark was still wrong — in the opposite direction.**
`vs_random_pctile` draws random days with random sides (expectation −0.86 pts),
but a long-only rule on *randomly chosen* days already earns +2.95. Measured:
**`LONG every day` — zero day-selection ability by construction — scores 0.780.**
So the fix was too *generous* in exactly the way `t_beta_adj` was too *strict*.
The agent added a **side-matched** benchmark (random days, same side
composition), which correctly scores `LONG every day` at **0.000**.

Three benchmark specifications, three different failure modes. Worth internalising.

**Second, `LONG after ≥2 down days` does not survive.** The agent reproduced my
object almost exactly (n=215 vs 199, +26.7 vs +22.95, t=+2.25 vs +1.75), so we
were scoring the same thing. Then it broke it:

| Test | Result |
|---|---|
| Side-matched z | +2.53 — **below** the 662-trial ceiling of ~3.0 |
| Fair trim-10 (trims bootstrap too) | +1.86 |
| **Median contrast** | **+0.75** |
| Per-year net | +48.0 → +29.4 → +23.5 → **+4.1** |
| On the Combine objective | **15.7% @3ct vs a 21.1% matched control** |

The median contrast of +0.75 is decisive: **the typical post-two-down-days
session is barely better than a random one.** The effect is a handful of large
rebounds, it decays monotonically to under five times friction by 2024, and on
the objective that actually pays it is *actively harmful*.

**I called this "the first thing to survive a properly specified benchmark." It
was not. Retracted.** It was correctly discarded in `18` — as a failure, not
merely as unpassable.

`LONG gap up + break prev high` also failed to reproduce (t=+1.36 vs the
reported +1.97, whole neighbourhood weak).

### 🚨 The control that reframes everything

> **ALL-LONG every day, 1 contract, no signal at all: 32.2% pass.**

Against the 33.3% theoretical ceiling, and against a ~27% coin-flip baseline.
**The honest drift reference is 32.2%, not 27%.** Every "beats 27%" claim in
this project — including the timing and exit results above — must be re-read
against 32.2% for any long-biased strategy.

The best long-side signal (`pre_move>0 & gap>0` @3ct = 36.7%) therefore beats
the honest reference by **+4.5pp, not +10**. And at 1 contract `pre_move>0`
(31.9%) is **indistinguishable from ALL-LONG (32.2%)**. The gap only opens at
2–3 contracts, where selection cuts ruin (56.3% vs 69.4%) at the same mean.

**Its value is that it lets you carry more size for the same drift — not that it
predicts anything.** That is a genuinely different claim, and a much weaker one.

### The one thread left

`pre_move>0` (first-hour direction) as a **day filter**, not a direction rule:
n=511, 4/4 years, and it *strengthens* under trimming (+2.93) and on the median
(+3.63) rather than collapsing. Mean-based z is +2.58, below the ceiling — real,
weak, **not a validate candidate**. `research/16-null-gate-results.md` killed it as a long/*short* rule,
where the short leg was the failure. As a filter it has never been tested.

## 20.5 Running totals

| | |
|---|---|
| Honest trial count | **2,302** (501 + 161 long-side + 458 sizing + 1,100 exits + 82 timing) |
| Zero-edge theoretical ceiling | **33.3%** |
| Coin-flip zero-edge baseline | ~27% pass |
| **ALL-LONG drift reference** | **32.2% pass** — the honest bar for any long-biased rule |
| Established candidates | **zero** |
| Validate tranche | **UNSPENT** |

## 20.6 What this means for the project

The sizing/exit dimension I called "highest value" in `19` is capped at ~5pp and
most of that is noise. **`19` §19.1 overstated it** — the "sizing is worth 100×
the alpha" claim came from comparing a *badly* sized strategy to a well-sized
one, which is a real effect but not evidence that sizing search is fertile.

Correct framing: **get sizing roughly right (1–2 contracts, moderate stop), then
stop optimising it.** The remaining ~5pp is not where a project succeeds or fails.

To exceed 33.3% you need directional edge. There is no way around the theorem.
The `≥2 down days` lead is the only candidate the project has ever produced —
and it needs the validate tranche, spent once, deliberately.

---

## 20.7 "Someone has to be winning" — the resolution

A fair objection: markets move, people profit, how did 2,302 trials find nothing?
Three answers, and the first inverts the premise.

### We found dozens of winners. Rejecting them was the job.

| Family | Best cell | How it would read alone |
|---|---|---|
| range/breakout | t_beta +3.06 | "4/4 positive years" |
| overnight/gap | t_beta +2.79 | "+76 pts/trade" |
| volume | t_beta +2.77 | "4/4 positive years" |
| exits | 34.3% pass | above the theoretical ceiling |
| long-side | z +3.77 | "1.000 percentile" |

Every one is a lucky winner, and any of them **reported alone would look like a
discovery**. Most retail strategies sold as edges are exactly this. Finding
nothing is not the absence of winners — it is their successful rejection.

### The detection floor: we could only see enormous edges

| | |
|---|---|
| Move distribution | mean +4.1 pts, **sd 157** |
| Signal-to-noise per trade | **0.026** |
| Noise ceiling at 2,302 trials | t = 3.49 |
| **Smallest detectable edge** | **17.3 pts/day** |
| The index's own unconditional drift | 4.1 pts/day |

**We could only detect edges 4.2× larger than the entire drift of the index.**
A genuinely valuable +6 pts/day edge would be completely invisible to this
search. *"We found nothing" means "nothing enormous," not "nothing."*

### Someone is winning, and one of them is in our own results

**ALL-LONG every day, 1 contract, no signal: 32.2% pass** — 1.1pp off the
theoretical ceiling. The index roughly doubled 2021–2025 and buying it captured
that. What it did **not** do is predict anything.

The professionals who win here mostly aren't predicting direction either:

| Who | What they actually earn |
|---|---|
| Market makers | the **spread** — direction-indifferent |
| HFT / latency | **speed** — infrastructure Topstep bans |
| Flow-informed | order flow we cannot see |
| Beta holders | just hold the index (see above) |
| Multi-strategy | 500 instruments — SNR scales with √N |

A firm running 500 uncorrelated instruments needs an edge **22× smaller** per
instrument than we do to reach the same confidence. That is the real asymmetry —
not information, but *diversification and constraint* (`10` §10.7).

### We chose the hardest available version of the problem

Predict the **sign** of a 5.5-hour move, in the most liquid equity index future
on earth, from public OHLCV that thousands of papers have already mined, once
per day, with no intraday management, under a $1,000 floor and a 90-day clock.

Change any one of those and it is a different problem. **The market being
inefficient somewhere does not mean it is inefficient here** — in its most
picked-over corner, at the horizon where noise is 38× the signal.

### The uncomfortable practical upshot

The best available play for *this* account is roughly: **be long, size sensibly,
and hope the index rises over your 63 sessions.** That reaches ~32% versus a
33.3% ceiling.

That is not a strategy. It is a leveraged directional bet on the S&P/Nasdaq over
a 90-day window, with a 60%+ chance of hitting the floor first. Calling it
anything else would be dishonest — and it is worth knowing *before* funding,
which is exactly what this research was for.
