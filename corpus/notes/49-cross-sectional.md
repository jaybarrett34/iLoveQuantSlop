# 49. The cross-section — 468 trials, one confound, and a $24.66 question

2026-09-06. The first relative-value work in this project: pairs, cross-sectional
momentum, lead-lag and dispersion across MNQ, MES, MYM and M2K on aligned
5-minute RTH bars. research/03-modeling-approaches.md §3.1 named the absence of a cross-section as the
structural handicap of the whole programme, and all 620 configurations in
research/47-the-guru-sweep.md were single-instrument. This is that direction, tested.

**Headline: after beta-neutralising, 0 of 136 cells clear the noise ceiling,
max |t| = 3.15 against 3.51. Before beta-neutralising, 10 of 113 clear — and
that difference is the finding.**

## 49.1 The history problem, and the ask — read this first

ProjectX exposes only the **active** contract (U26 for all four) and serves at
most **11,592 five-minute bars** for it. Every symbol returned exactly that,
in one page, with a 20,000 limit — so it is the full extent available, not a
pagination artifact.

```
MNQ MES MYM M2K   11,592 bars each   2026-07-09 .. 2026-09-04
aligned RTH:      3,276 bars/instrument, 42 sessions, 78 bars every session
timestamp sets:   IDENTICAL across all four; intersection = 11,592; zero gaps
```

**42 sessions.** The detection floor that follows from it: median session gross
sd is $412, so reaching |t| = 3.51 on 42 sessions requires **$223/session of
gross edge — 0.54 of a session standard deviation.** Nothing subtle is visible
here and nothing here is out-of-sample. Treat every number below as
provisional in the strict sense.

**The fix, costed.** Databento `ohlcv-1m` GLBX.MDP3 parent symbology,
2021-01-01 .. 2026-01-01, dry-run priced today:

| symbol | cost |
|---|---|
| MES.FUT | $9.60 |
| MYM.FUT | $7.69 |
| M2K.FUT | $7.37 |
| **total (MNQ already pulled)** | **$24.66** |

Credits remaining are ~$114.57 of the original $125. The existing pipeline
(`harness/aggregate.py` aggregate → select_front → back_adjust, then
`harness.data.build_continuous`) already produced `data/mnq_5m_continuous.json`
from exactly this input, so the work is a rerun, not a build. That would take
this family from 42 matched sessions to **~1,032**, a 25x increase in sample —
the detection floor falls from 0.54 sd to 0.11 sd.

**This spend was NOT made.** It is the user's money and the user's call.
`cross_sectional.load_aligned(source="databento")` is already wired and raises
a message pointing here. This is the single highest-value action available to
the project right now.

## 49.2 Costs are per leg, and they are not equal

A spread pays two round turns. It also pays them at very different rates,
because 4 ticks of slippage is $2.00 on MNQ but $5.00 on MES, and because
dollar-neutral sizing means very different contract counts.

| | tick | $/pt | fee RT | **cost RT** | beta | contracts @$50k | **cost, bps** | med vol/bar |
|---|---|---|---|---|---|---|---|---|
| MNQ | 0.25 | 2.00 | 1.22 | **$3.22** | 1.38 | 0.84 | **0.54** | 16,581 |
| MES | 0.25 | 5.00 | 1.22 | **$6.22** | 0.86 | 1.33 | **1.65** | 7,749 |
| MYM | 1.00 | 0.50 | 1.22 | **$3.22** | 0.67 | 1.90 | **1.22** | 680 |
| M2K | 0.10 | 5.00 | 1.22 | **$3.22** | 1.09 | 3.35 | **2.16** | 502 |

So the round-turn cost of a spread at $<REDACTED> notional per leg ranges from
**$8.82 (MNQ/MYM)** to **$19.02 (MES/M2K)** — a 2.2x spread across the six
pairs, and more than double the "$6.44" a flat two-round-turns assumption
gives. Full set: MNQ/MYM $8.82, MNQ/MES $10.95, MNQ/M2K $13.48, MES/MYM
$14.35, MYM/M2K $16.89, MES/M2K $19.02.

**The 4-tick slippage figure is MEASURED on MNQ only (research/32-exit-slippage-was-never-measured.md, research/35-protective-bracket.md).**
For MYM and M2K it is an assumption applied to contracts trading **24x and 33x
less volume per bar**. §49.7 shows that assumption is load-bearing.

Sizing is by **equal notional per leg**, not equal $/point. Matching $/point
(5 MNQ : 2 MES) equalises point sensitivity but leaves ~$240k against ~$65k of
notional, which is not a hedge. The parent brief's definition was not used.

## 49.3 The tally

468 trials: 360 P&L cells attempted (249 scoreable at the ≥30-session gate;
**111 had too few trading sessions to score and are counted anyway**), 72
cross-correlation cells, 36 partial-regression cells. Ceiling
√(2 ln 468) = **3.51**.

224 of those 360 P&L cells are the beta-neutral **re-scorings** of the same 112
raw cells rather than new searches. Counted the strict way — 224 trials — the
ceiling is 3.29 and exactly one more cell clears it: raw MNQ/M2K at 3.33, by
0.04. Beta-neutral it clears neither ceiling. **The verdict is not sensitive to
how the re-scorings are counted.**

| family | variant | cells | t>0 | net>0 | max abs t | mean t | passed |
|---|---|---|---|---|---|---|---|
| pairs | raw, dollar-neutral | 36 | 31 | 8 | 4.04 | +1.76 | 2 |
| pairs | **beta-neutral** | 36 | 29 | 1 | 3.03 | +0.85 | **0** |
| pairs | **beta-neutral, residual signal** | 36 | 27 | 1 | 3.15 | +1.05 | **0** |
| xsec momentum | raw, dollar-neutral | 32 | 0 | 0 | 4.00 | −2.75 | 8 |
| xsec momentum | **beta-neutral** | 32 | 0 | 0 | 2.60 | −1.49 | **0** |
| xsec momentum | **beta-neutral, residual** | 32 | 0 | 0 | 2.99 | −1.56 | **0** |
| lead-lag trade rules | — | 36 | 22 | **0** | 2.28 | +0.28 | 0 |
| dispersion gates | — | 9 | 1 | **0** | 1.52 | −1.58 | 0 |

**Raw: 10 of 113 pass. Beta-neutral: 0 of 136, best 3.15.**

## 49.4 The beta confound — the finding

The four have very different betas against the equal-weight index factor:
**MNQ 1.38, M2K 1.09, MES 0.86, MYM 0.67.**

A **dollar**-neutral long-winner/short-loser basket is therefore **not factor
neutral**. After a market up-move the winner is mechanically the high-beta
name, so the basket ends up net LONG the factor; a z-score fade on MNQ/MES
after an up-move ends up net SHORT it. If the index factor itself mean-reverts
over the hold, both families "work" with **zero cross-sectional content** —
a directional bet on one two-month regime, which is precisely the failure mode
of research/26-audit-critical.md–28.

The factor did mean-revert over exactly the holds these rules use:

```
market 12-bar past -> next 12 bars   rho = -0.090   (n_eff ~189, t_eff -1.23)
market 24-bar past -> next 12 bars   rho = -0.114   (n_eff  ~74, t_eff -0.97)
```
Individually weak once the overlap is deflated, but in the right direction and
large enough in dollars to matter.

Scoring every cell twice settles it. Beta-neutralising costs nothing to
implement — it is a change of **contract ratio**, not an extra leg — so this is
not a handicap, it is the honest version.

| cell | raw | + beta-hedged | residual signal + hedged |
|---|---|---|---|
| xsec lb12 h24 2v2 | **−4.00** ($−584) | −2.60 ($−339) | −2.99 ($−341) |
| xsec lb24 h12 1v1 | **−3.54** ($−527) | −2.23 ($−246) | −1.93 ($−253) |
| xsec lb24 h3 2v2 | **−3.93** ($−159) | −2.07 ($−80) | −2.00 ($−91) |
| pairs MNQ/MES h12 | **+2.96** ($+166) | +1.58 ($+61) | **+0.11 ($+5)** |
| pairs MNQ/MYM h12 | +1.66 ($+134) | **−0.42** ($−32) | −0.39 ($−32) |
| pairs MNQ/M2K h12 | +3.33 ($+213) | +3.03 ($+158) | +2.75 ($+129) |
| pairs MES/M2K h12 | +2.50 ($+112) | +2.37 ($+110) | +3.07 ($+135) |

**Roughly 40–100% of the dollar effect was market timing, not cross-section.**
MNQ/MES — the most "obvious" stat-arb pair and the source of the single
largest t in the whole study — goes to **t = +0.11** once its Δβ of +0.52 is
removed. It was a short-the-factor trade wearing a spread's clothes.

Corroborating: across the six pairs, **corr(|Δβ|, mean t) = +0.51**, and the
one pair that never worked (MES/MYM, 1 of 6 cells positive) has the smallest
|Δβ| at 0.19.

What survives the hedge is only the two pairs containing **M2K** — the Russell,
the one genuinely different factor in the set (small-cap vs large-cap):
MNQ/M2K 6/6 cells positive, max t +3.00; MES/M2K 5/6, max t +3.15. **Neither
clears 3.51, and neither is net-positive after cost except one cell at
+$21/session.** That is a plausible-looking residue, not a result.

## 49.5 Lead-lag: there is none

This was the most directly tradeable thing in the family if it existed. It
does not.

The raw cross-correlations look spectacular — **14 of 72 cells clear the 0.052
expected-max-of-72 threshold**, topping out at MES(t−2)→MNQ ρ=+0.070, z=+3.95.
Every one is an artifact of a shared factor with 10–15 minute autocorrelation:

```
own autocorrelation, k = 1..6
  MNQ    -0.010 +0.064 +0.025 +0.048 -0.024 -0.009
  MES    -0.026 +0.066 +0.059 +0.029 +0.006 -0.001
  MYM    -0.017 +0.035 +0.039 -0.005 +0.031 -0.010
  M2K    -0.027 +0.037 +0.036 +0.012 -0.023 -0.009
  MARKET -0.021 +0.066 +0.061 +0.021 -0.004 -0.009
```

The cross-correlations at k=2,3 (+0.05 to +0.07) are **indistinguishable from
each instrument's own autocorrelation at the same lag, and from the market
factor's.** A market-wide lag-2/lag-3 effect appears identically in every
ordered pair, in **both** directions — and it does: MES(t−2)→MNQ is +0.070
while MNQ(t−2)→MES is +0.060.

The test that separates lead-lag from shared structure is the **asymmetry**:

```
largest |rho_XY(k) - rho_YX(k)| over all 36 ordered-pair-lags
  k=1  MNQ->MYM -0.029 vs MYM->MNQ +0.009   asym -0.038   z = -1.52
  k=4  MNQ->M2K +0.036 vs M2K->MNQ -0.001   asym +0.037   z = +1.48
ceiling for the max of 36: z = 2.68
```

**Max asymmetry z = 1.52 against a ceiling of 2.68.** No pair leads any other.

The partial regression Y_t ~ X_(t−k) + **Y_(t−k)** — controlling the *matched*
own-lag, which is what a market-wide lag-k effect loads on — leaves three cells
at t = 2.9–3.1 against a family ceiling of 2.68, and they are **symmetric**:
MNQ(t−3)→MYM t=+2.95 *and* MYM(t−3)→MNQ t=+2.91. Symmetry is the signature of
shared residual structure, not of a lead.

Converted into the only thing that matters — a rule — **36 leader→follower
trade cells produce a maximum |t_gross| of 2.28 and net P&L above zero in
exactly 0 of them.**

**Verdict: no lead-lag exists between these four at 5-minute resolution.**
What exists is 10–15 minutes of market-wide autocorrelation in the index
factor during this window. This is the expected answer — modern ES/NQ lead-lag
lives at the millisecond-to-second scale, which is unreachable under Topstep's
HFT prohibition (research/03-modeling-approaches.md §3.3, research/05-topstep-constraints.md §5.5) and irrelevant at 5-minute bars.

## 49.6 Dispersion: correlation is a volatility proxy

Trailing average pairwise correlation does relate to the size of the next 30
minutes on MNQ (ρ = +0.211, low tercile 7.1 bps vs high tercile 14.1 bps
median absolute move). But it is 0.44 correlated with trailing realised
volatility, and volatility is the operative variable:

```
partial (correlation | vol)   raw t = +3.98  ->  deflated for 6-bar overlap  +1.63
partial (vol | correlation)   raw t = +11.25 ->  deflated                    +4.59
```

**Correlation adds nothing detectable beyond volatility.** This is research/47-the-guru-sweep.md
§47.4's finding again in new clothes — volume was a proxy for range, and
cross-instrument correlation is a proxy for volatility. Size on realised
volatility; the cross-section adds no magnitude information.

As a directional gate it is worse than useless: 9 scoreable cells, max |t|
1.52, net>0 in none.

## 49.7 The economics, if you ignore everything above

Suppose one takes the best raw cell on faith. MNQ/M2K, 24-bar window,
fade |z|>1.5, hold 12 bars, 8.3 trades/session:

```
gross/session  +$212.7    net/session  +$100.5    t_gross +3.33
```

Beta-neutral, the same cell is **t=+3.03, +$45.5/session net**; with a residual
signal as well, **t=+2.75, +$21.5/session**. Everything below is about the raw
version, which is the flattering one.

It survives a lot: entry delayed by 1, 2, 3 and even **6 bars** holds
+3.33/+3.34/+3.29/+3.48, which rules out a stale-print or bid-ask-bounce
explanation; drop-one-session |t| stays in [3.11, 3.83]; thirds of the window run
+159/+183/+296, all same sign; 33 of 42 sessions positive. Integer sizing is
convenient — 1 MNQ is $<REDACTED> and 4 M2K is $<REDACTED>, so **1 MNQ : 4 M2K** is
0.4% from dollar-neutral and gives $+246 gross / $+112 net per session.

Three things kill it anyway.

1. **It does not clear its own shuffled control.** Sign-randomising the same
   trades gives a maximum |t| of **3.94** across 400 reps, against the
   observed 3.33. The observed value is inside what randomness produces.
2. **It is 40% market timing** (§49.4), and the beta-neutral version at
   t=+3.03 does not clear 3.51 either.
3. **It is entirely a bet on the slippage assumption.** Holding MNQ at its
   measured 4 ticks and varying only the thin leg:

```
M2K slippage   4t      6t      8t     12t     16t     24t
net/session   +$100    +$73    +$45    -$11    -$66   -$177
```

   Break-even is **~11 ticks** on a contract trading 502 lots per 5-minute
   bar — 33x thinner than the MNQ on which 4 ticks was measured. Nothing in
   this project has measured M2K slippage. If it is 2.75x MNQ's, the edge is
   zero; if it is 3x, it is negative. **The slippage assumption is doing all
   the work**, which is the research/46-the-cost-artifact.md lesson in a new place: the accounting,
   not the market, is producing the number.

The MNQ/MES cells are worse on all three counts, and the one with the largest
t in the entire study (MNQ/MES N24 k1.5 h3, t=+4.04) is **net −$47/session** —
a gross edge of **$6.71/trade against $10.89 of cost**. It is significant and
it loses money, which is research/46-the-cost-artifact.md's artifact seen from the other side: the
market is predictable here and the prediction is worth less than the fee.

## 49.8 What this establishes

1. **There is no lead-lag between the four micro equity indices at 5-minute
   resolution.** Asymmetry z = 1.52 vs 2.68; 36 trade rules, max |t| 2.28,
   zero net-positive. The apparent cross-correlations are shared-factor
   autocorrelation and appear equally in both directions.
2. **Dollar-neutral is not factor-neutral, and the difference was 40–100% of
   every apparent result here.** This is a new failure mode for this project
   and it should be checked on anything multi-instrument from now on. The most
   attractive single number in the study (MNQ/MES fade, t=+2.96 at h12) goes to
   **t=+0.11** when its Δβ is removed.
3. **Zero of 136 beta-neutral cells clear the ceiling.** The cross-section, as
   accessible on this account at 5-minute bars, contains no directional edge
   that 42 sessions can see. The theoretical argument in research/03-modeling-approaches.md §3.1 was
   sound; the data available to act on it is not sufficient to test it.
4. **Cross-instrument correlation is a volatility proxy**, adding nothing
   beyond realised vol to the magnitude model. Third time this project has
   found a candidate feature that was range/vol in disguise (volume in
   research/36-volume-decomposed-and-the-news-filter.md→47, time-of-day in research/43-time-of-day.md→47, correlation here).
5. The one residue worth naming: **the two pairs containing M2K survive
   beta-neutralisation** (MNQ/M2K 6/6 cells positive, MES/M2K 5/6), which is
   what a genuine large-cap/small-cap relative-value effect would look like.
   It does not clear the ceiling, it does not clear its shuffled control, and
   it is not net-positive at any honest slippage assumption. **It is a
   hypothesis, not a finding.**

## 49.9 Pre-registration and discipline

**2026-07-09 .. 2026-09-04 is now SPENT for cross-sectional work.** It was
post-explore data used as an explore tranche for a family with zero prior
trials, which is legitimate, but it cannot later serve as this family's
validate set. Any future cross-sectional test must use data outside it.

> **H8.** On the four micro equity-index futures, a **beta-neutral** intraday
> spread between MNQ (or MES) and **M2K** — 24-bar trailing z-score, fade
> |z| > 1.5, hold 12 bars — has positive gross expectancy.
>
> **Test.** ≥400 sessions of matched history outside 2026-07-09..09-04.
> **Decision:** t_gross per session > 3.5 (the ceiling for the 468 trials
> already spent) AND positive in ≥3 of 4 calendar years AND net-positive at a
> MEASURED M2K slippage, not an assumed one.
> **Stop rule:** if the history is not obtained by 2027-03-01, report
> underpowered and close the family.

Prerequisite for H8, in order: (1) the $24.66 Databento pull — the user's
decision; (2) a measured M2K and MYM slippage figure, which the live bot
cannot supply because it trades MNQ only.

Nothing deployed. Nothing in the live path changed. The frozen MNQ spec stays
frozen (research/37-the-cross-section-says-no.md §37.6).

---

# 49-B. RE-RUN AT 28x SAMPLE — the Databento pull

2026-09-07. The $24.66 was authorised and spent. Everything above was computed
on 42 sessions; everything below is computed on **1,185**. The original
section is left standing unedited, because the comparison between the two is
now the most instructive thing in this note.

## 49B.1 What arrived, and the correctness check

Four 1-minute front-month back-adjusted Databento series, 2021-01-03 ..
2025-12-31, aggregated locally to 5-minute RTH by `cs_build.py`.

```
1,556 calendar sessions delivered (the full CME day, incl. the overnight)
1,289 have an RTH window present in all four contracts
1,245 have a COMPLETE RTH window (>=60 bars)      97,110 bars/instrument
1,185 SCORED, after the 60-session rolling-beta warm-up
      2021-03-31 .. 2025-12-31,  92,430 bars/instrument
```

1,185 scoreable against 42 is **28x**, not the 37x the calendar-session count
suggests; the RTH filter and the beta warm-up account for the difference.

**The aggregation was verified against the series the rest of the project
already uses.** `cs_build.py verify` re-aggregates MNQ from the 1-minute file
and compares it to `data/mnq_5m_continuous.json` (what `short_horizon.bars()`
serves):

```
continuous-series bars in the overlap window   98,988
this pipeline's bars                           98,988
timestamps in both                             98,988   (only-in-A 0, only-in-B 0)
sessions with identical bar counts              1,289 / 1,289
|return difference| over 97,699 pairs   median 1.1e-16   max 1.3e-15
pairs differing by more than 1e-6                   0
```

Bar for bar identical to floating-point precision. The pipeline is not the
weak link.

**This sample is NOT independent of the project's earlier MNQ work.**
2021-2025 spans the explore, validate and vault tranches, all of which
research/26-audit-critical.md C1 established were already spent. It *is* independent of section
49's 2026 window, which matters below.

## 49B.2 The detection floor, as promised

| | sessions | median session gross sd | edge needed for \|t\|=3.51 | in sd |
|---|---|---|---|---|
| §49 (ProjectX) | 42 | $412 | **$223/session** | 0.541 |
| §49-B (Databento) | 1,185 | $481 | **$49.0/session** | **0.1019** |

A **5.3x** improvement in the sd-denominated floor, which is √(1185/42) = 5.31
exactly. Trials and grid are unchanged, so the ceiling is unchanged at 3.51.

## 49B.3 The tally

```
P&L cells attempted 360, ALL 360 now scoreable (at 42 sessions only 249 were)
correlation cells 72, partial cells 36  ->  TRIALS 468, ceiling |t| > 3.51

PASSED raw (dollar-neutral):   3 of 152    max |t| 4.92
PASSED beta-neutral:           2 of 208    max |t| 4.33
PASSED **and** net-positive:   0
Cells net-positive at all:     0 of 360
```

## 49B.4 H8 is dead, and section 49 said what would kill it

H8 was pre-registered in §49.9 on 42 sessions of 2026 data. 2021-2025 is
**genuinely out of sample with respect to it** — a different five years,
formed before it was tested. Its three decision criteria and the answers:

| criterion | required | actual |
|---|---|---|
| t_gross per session | > 3.5 | **+0.97** (MNQ/M2K, beta-neutral) |
| positive in ≥3 of 4 years | yes | 4 of 5 — the only one it passes |
| net-positive at honest slippage | yes | **−$188/session** |

```
MNQ/M2K N24 k1.5 h12   42 sessions        1,185 sessions
  raw t                     +3.33               +0.80
  beta-neutral t            +3.03               +0.97
  gross/session            +$212.7             +$19.1
  shuffled control    |t| 3.33 vs max 3.94   |t| 0.97 vs p95 1.98
  five contiguous blocks         -        +140  -13  -103  +50  +41
MES/M2K N24 k1.5 h12   t +3.15  ->  +1.64
integer 1 MNQ : 4 M2K  gross/session +$246  ->  +$22   (by year +111 +19 -62 +43 +21)
```

**The 42-session window overstated the MNQ/M2K gross edge by 11x** and its
sign flips across contiguous blocks of the long sample. §49.7 named exactly
this risk and it was right. H8 is closed: **not supported.**

## 49B.5 The beta confound survives, its direction does not

Betas were re-estimated as a **60-session trailing rolling window**, so no
cell can see its own beta. Two things the long sample changes:

```
beta on the equal-weight factor       MNQ     MES     MYM     M2K
  whole sample 2021-2025             1.126   0.907   0.772   1.195
  2021                               1.028   0.818   0.720   1.434
  2022                               1.175   0.918   0.767   1.140
  2023                               1.148   0.911   0.756   1.185
  2024                               1.087   0.856   0.714   1.343
  2025                               1.055   0.886   0.803   1.256
  (§49's 42-session estimate)        1.383   0.861   0.666   1.090
```
(The §49 row is a static whole-window regression on 42 sessions; the rows above
it are the means of the 60-session ROLLING estimates actually used to score.
The comparison is of two estimators as well as two samples, but the rolling
estimate never exceeds 1.19 for MNQ in any year, so the gap is the sample.)

1. **The 42-session betas were themselves wrong.** On five years **M2K has the
   highest beta, not MNQ** — the opposite of what the short window said, and
   the |Δβ| ordering that §49.4 used to rank the pairs does not survive. Betas
   also drift materially year to year (M2K 1.43 → 1.14 → 1.19 → 1.34 → 1.26).
2. **The factor's autocorrelation flipped sign.** Jul-Sep 2026 had
   ρ = −0.09 to −0.11 at 12-24 bars; 2021-2025 has **+0.033 to +0.042**
   (t_eff +1.4 to +2.4). So on the long sample beta-neutralising mostly
   *raises* t rather than lowering it — MNQ/MES N24 h12 goes +1.32 → **+2.50**.

**The methodological finding stands: dollar-neutral is not factor-neutral, and
it moves t by 1 to 2 units in either direction.** What does not stand is
§49.4's claim about the *direction* and *size* of the bias; that was a
property of one two-month regime, not of the instruments. Any multi-instrument
work must still be scored both ways — but neither way can be assumed to be the
conservative one.

## 49B.6 LEAD-LAG: at this sample size, it EXISTS

This is the answer that changed. §49.5 concluded no lead-lag; that conclusion
was correct **for 42 sessions** and is wrong for 1,185.

```
ASYMMETRY  rho_XY(k) - rho_YX(k)          n = 90,060,  SE(rho) = 0.0033
  k=1  MYM->M2K -0.0105 vs M2K->MYM +0.0087  asym -0.0192  z = -4.08  CLEARS
  k=1  MNQ->MYM +0.0046 vs MYM->MNQ -0.0107  asym +0.0153  z = +3.25  CLEARS
  k=5  MNQ->M2K +0.0075 vs M2K->MNQ -0.0073  asym +0.0147  z = +3.13  CLEARS
  k=1  MES->MYM +0.0036 vs MYM->MES -0.0099  asym +0.0135  z = +2.86  CLEARS
family ceiling 2.68; global ceiling 3.51 — the top cell clears BOTH
(at 42 sessions the maximum was 1.52)

PARTIAL  Y_t ~ X_(t-k) + Y_(t-k)          ceiling |t| 2.68
  M2K(t-1) -> MYM  t = +4.93      MNQ(t-2) -> MES  t = +4.46
  MYM(t-1) -> MNQ  t = -4.13      M2K(t-1) -> MES  t = +4.05
```

The structure is a **liquidity ordering**, and it is visible directly in the
one-bar trade matrix. Sign of X's bar-i return → trade Y at i+1's open, hold
one bar; the **diagonal is Y's own lag-1 reversal**, i.e. its bid-ask bounce,
which is the control the whole family needs:

```
              ->MNQ     ->MES     ->MYM     ->M2K
  MNQ         -2.10     -3.08     -1.67     -4.36
  MES         -2.54     -3.53     -1.66     -4.92
  MYM         -2.59     -3.15     -1.16     -3.50
  M2K         +0.08     -0.42     +0.61     -2.70

  into M2K: own |t| 2.70  vs best cross 4.92 (MES)   CROSS EXCEEDS OWN
  into MNQ: own |t| 2.10  vs best cross 2.59 (MYM)   CROSS EXCEEDS OWN
  into MES: own |t| 3.53  vs best cross 3.15 (MYM)   own dominates
```

**The M2K row is flat and every other row is not.** M2K's own previous bar
predicts the other three barely at all (+0.08, −0.42, +0.61), while every
other instrument predicts M2K strongly, and better than M2K's own previous bar
does. Median RTH dollar volume is MNQ **$315M** per 5-minute bar, MES $207M,
MYM $14.4M, **M2K $6.3M** — a 50x gap between the liquid and the thin pair, so
"the thin contracts follow the liquid ones" is well supported.

**One direction does not fit and is not claimed.** The largest single
asymmetry, M2K↔MYM at k=1, has M2K(t−1) predicting MYM *positively* — M2K
leading MYM — and the partial agrees (t=+4.93). M2K is the thinner of the two
by contracts (614 vs 777) and by dollar volume ($6.3M vs $14.4M), so a pure
liquidity ordering predicts the opposite. What the data supports is the weaker
statement: **M2K and MYM both follow MNQ and MES; the M2K↔MYM direction is
mixed and is not explained here.** No mechanism is proposed for it.

### And it is 30 to 72 times too small to trade

Best case, with perfect conditioning, a correlation of ρ captures
ρ·σ(Y)·E|z| per trade:

| | ρ | best-case capture per $50k leg | cost | underwater by |
|---|---|---|---|---|
| M2K(t−1)→MYM | +0.0087 | **$0.293** | $9.16 | **31x** |
| MES(t−1)→M2K | −0.0071 | $0.371 | $16.77 | **45x** |
| MNQ(t−1)→M2K | −0.0052 | $0.272 | $16.77 | 62x |
| MES(t−1)→MYM | +0.0036 | $0.121 | $9.16 | 76x |

Costs are the median session at 4 ticks of slippage — the same basis as the
fees-only figures in §49B.7, so no leg is quoted two ways.

As actual rules: 36 leader→follower cells, max |t_gross| 4.92, **net-positive
in 0 of 36**; the best gross cell (M2K→MYM h3, +$45.9/session gross) is
**−$577/session net**.

**So the honest answer to "does a lead-lag exist" is: yes, and it is worth
about a third of a dollar against a nine-dollar round turn.** Detecting it required
90,060 observations. Trading it requires costs roughly 40x lower than a retail
micro-futures account can obtain, which is the research/03-modeling-approaches.md §3.3 conclusion about
DeepLOB arriving by a different road.

## 49B.7 The one real gross effect, and why no cost assumption saves it

The strongest surviving cell in the study is a genuine relative-value
reversion between the S&P and Russell micros:

```
MES/M2K  N=12 (1 hour) z-score, fade |z|>1.5, hold 3 bars, BETA-NEUTRAL
  t_gross +4.33   (clears 3.51)      gross/session +$41.6
  5 of 5 years positive:  2021 t+2.66  2022 t+3.02  2023 t+0.49  2024 t+3.00  2025 t+0.61
  shuffled control  |t| 4.33 vs p95 2.10, max 3.27      BEATS its own shuffle
  entry delay 1/2/3/6 bars   +4.33 / +2.52 / +2.23 / +1.28   decays as a 15-min edge should
                             (beta-neutral; the raw-signal version runs +4.07 / +2.61 / +2.08 / +1.14)
  five contiguous blocks   +86  +44  +8  +55  +15         same sign in all five
```

That is as clean as anything this project has produced. And:

```
gross per trade                                              +$2.58
net per trade at 0 ticks of slippage — FEES ONLY             -$5.94
                1 tick                                      -$11.00
                2 ticks                                     -$16.06
                4 ticks (the measured MNQ figure)            -$26.18
```

**It loses at zero slippage, by 2.3x.** Fees alone on a two-leg micro spread
at $<REDACTED> notional per leg are $9.08 for MES/M2K, $9.82 for MYM/M2K, $8.37
for MNQ/M2K, $4.75 for MNQ/MES. Across all 360 cells, **the best ratio of
gross edge to total cost anywhere in the study is 0.37**, and **0 of 360 cells
are net-positive**.

This is not a slippage-assumption problem, and §49.7's whole discussion of
whether M2K slips 4 or 11 ticks is moot at the larger sample: the effect is
one quarter of the *fee*. No execution improvement available to a retail
account closes a 2.7x gap to the exchange's own schedule.

## 49B.8 DISPERSION: this one reverses, and it is the useful result

§49.6 said cross-instrument correlation adds nothing beyond realised
volatility. That was a power problem. Sampling the target on a **stride of 6
bars so no two observations overlap** — an honest sample rather than §49.6's
crude √6 deflation:

```
n = 9,480 non-overlapping
  partial t (correlation | vol)   +5.48     clears the 3.51 ceiling
  partial t (vol | correlation)  +28.08     still dominant, as it must be
  rho(correlation, |30-min move|) +0.251    rho(vol, |30-min move|) +0.364
```

**Average pairwise correlation across the four indices is an incremental
predictor of the size of the next 30 minutes, beyond trailing realised
volatility.** It is not a direction signal and it is small next to vol, but it
is the only thing in this whole family that both clears its ceiling and is
usable — because it feeds the magnitude model of research/47-the-guru-sweep.md §47.4, which is the
one validated result the project has, and magnitude models are consumed by
position sizing, which pays no per-signal cost.

That is the single actionable output of the cross-section: **not a trade, a
feature.**

## 49B.9 What the re-run establishes

1. **H8 is not supported.** The M2K pairs candidate was a 42-session artifact;
   its gross edge shrank 11x and its sign flips across blocks of the long
   sample. The family is closed.
2. **Lead-lag exists** between these four at 5-minute resolution — the thin
   contracts (M2K, MYM) follow the liquid ones (MNQ, MES), verified against
   each follower's own lag-1 bounce. The M2K↔MYM direction is mixed and no
   mechanism is claimed for it. It is worth $0.12–$0.37 per $<REDACTED> leg
   against $9.16–$16.77 of cost: **31x to 76x underwater**, net-positive in
   0 of 36 trade rules.
3. **Relative-value reversion between index micros is real** (MES/M2K,
   t=+4.33, 5/5 years, beats its shuffled control) **and is one quarter of the
   fee.** Zero of 360 cells are net-positive at any slippage assumption
   including zero. This is research/47-the-guru-sweep.md §47.5's conclusion reproduced on an
   entirely different strategy family: *gross edge is real, small, and
   smaller than the cost of collecting it.*
4. **Dollar-neutral is not factor-neutral** — confirmed, but the *direction*
   of the bias is regime-dependent (factor autocorrelation was −0.10 in
   Jul-Sep 2026 and +0.04 across 2021-2025), so neither scoring is the
   conservative one and both must be reported. The 42-session beta estimates
   were themselves wrong about which instrument is the high-beta one.
5. **Cross-instrument correlation IS an incremental magnitude feature**
   (partial t=+5.48 overlap-free), reversing §49.6. It belongs in the sizing
   model, not in an entry rule.
6. **What 42 sessions bought:** one dead candidate promoted, one live effect
   missed, and a beta ordering that was backwards. Every conclusion in §49
   that depended on the *magnitude* of an estimate was wrong; the conclusions
   that depended on *method* — score gross per session, count every trial,
   control the factor, control the follower's own lag — all held. That is the
   argument for the $24.66 and it is the argument for spending it earlier next
   time.

Nothing deployed. Nothing in the live path changed. The frozen MNQ spec stays
frozen (research/37-the-cross-section-says-no.md §37.6). The one output that should propagate is §49B.8's
correlation feature, and it belongs to the sizing model, which is gated by
research/24-consistency-inverts-sizing.md's consistency rule before it can influence anything.
