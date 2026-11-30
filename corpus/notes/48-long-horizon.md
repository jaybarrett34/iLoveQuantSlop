# 48. Long horizons — the cost hurdle really does collapse, and it still isn't enough

2026-09-06. research/47-the-guru-sweep.md swept 620 configurations of the retail canon at holds of
3-24 bars and found nothing above the noise ceiling. research/46-the-cost-artifact.md showed the
detection floor there was $5.43/trade against a $3.22 round turn. The obvious
next move is the one the cost structure suggests: **the fee is charged per
round turn, not per unit time**, so hold longer and the fee shrinks relative
to the move.

This note tests that. 92 configurations, MNQ 5-minute RTH, explore tranche
only (1,032 sessions, 79,293 bars, 2021-01-04 .. 2024-12-31), significance on
gross P&L per session (research/46-the-cost-artifact.md). Code: `long_horizon.py`. Numbers:
`results/long_horizon.json`.

## 48.1 The tally

| family | cells | passed raw | passed drift-removed | best \|t_gross\| |
|---|---|---|---|---|
| A1 day-signal hold ladder (6-72 bars) | 21 | 0 | 0 | 1.26 |
| A2 FVG continuation ladder (3-60 bars) | 21 | 0 | 0 | **2.59** |
| A2b same ladder, entry window held fixed | 14 | 0 | 0 | 2.49 |
| A3 plain "morning direction" benchmark | 7 | 0 | 0 | 1.65 |
| B overnight / close-to-open | 9 | 0 | — | 1.25 |
| C day-scale momentum / reversal | 20 | 0 | 1 (dies, §48.6) | 2.18 |
| **total** | **92** | **0** | **1** | |

Noise ceiling at 92 trials: **|t| = 3.01**. Nothing clears it, and no
permutation control rescues anything — §48.7 explains why the control could
not have. The project's cumulative trial count is now roughly 4,150, so the
honest ceiling is higher still.

## 48.2 The premise is half right, and the wrong half matters

The task framing said three things. One is true, two are not, and separating
them is most of the value here.

**TRUE — cost as a fraction of the move collapses.** Measured, not asserted:

```
hold   mins   sigma of move   cost/sigma   n non-overlap   best-case floor
   3     15        $78.09         4.1%          26,431         $1.44
   6     30       $102.58         3.1%          13,215         $2.68
  12     60       $137.43         2.3%           6,607         $5.07
  24    120       $185.82         1.7%           3,303         $9.70
  48    240       $260.32         1.2%           1,651        $19.22
  60    300       $303.14         1.1%           1,321        $25.02
  72    360       $355.98         0.9%           1,101        $32.19
  78    390       $444.50         0.7%           1,016        $41.84   1 session
 390   1950       $975.18         0.3%             203       $205.33   5 sessions
1560   7800     $1,868.44         0.2%              50       $792.71  20 sessions
```

$3.22 is 4.1% of a 15-minute move and 0.2% of a month-long one. That is a 20x
reduction in the hurdle, exactly as predicted.

The floor column is a **best case**: it assumes a rule that trades every
non-overlapping window (26,431 of them at hold 3). A real signal firing n_h
times has floor `3·sigma_h/sqrt(n_h)`, which is why research/46-the-cost-artifact.md measured $5.43 at
this horizon rather than $1.44.

**FALSE — "net edge improves with horizon purely from cost amortisation even
with zero real edge."** It does not. With zero gross edge, net is `0 - $3.22`
at every hold. Measured directly, random signs on the same entries, averaged
over 400 draws:

```
hold      6      12      24      36      48      60      72
gross  +0.05   -0.05   -0.25   +0.42   +0.41   -0.07   -1.19
net    -3.17   -3.27   -3.47   -2.80   -2.81   -3.29   -4.41
```

Flat at -$3.22 across a 12x range of holds — as it must be analytically, since
E[net] = E[gross] - $3.22 and E[gross] = 0 by construction. The table only
illustrates it. **There is no baseline improvement to subtract off.** Nothing
amortises in dollars, because the numerator is zero. What amortises is cost *as a fraction of dispersion*, and
that only helps if there is a fraction of dispersion to collect.

**FALSE AS STATED — "longer horizons are where a small edge becomes
detectable."** The dollar detection floor is roughly `3·sigma_h/sqrt(n_h)`.
sigma grows like sqrt(h); n falls like 1/h under non-overlap. So the floor
**rises** with horizon — from $1.44 at 15 minutes to $41.84 at one session to
$792 at a month. Whether detection actually gets easier depends entirely on
how the *edge* scales:

| edge scaling | example | edge/floor as h grows |
|---|---|---|
| fixed dollars per trade | a microstructure tick | **falls** — harder |
| fixed IC (edge ∝ sigma ∝ sqrt h) | most signals | **flat** — no easier |
| persistent drift (edge ∝ h) | trend | **rises** — easier |

Long horizons are where a small edge becomes **profitable**, not where it
becomes **visible**. Those are different problems and this project had been
conflating them.

## 48.3 The hold ladder was confounded, and the fix changes the reading

The naive ladder — sweep hold from 3 to 60 bars on all entries — is not a
clean experiment. At hold 3, entries span the whole session. At hold 60, only
signal bars 0-16 leave room for the exit, so "longer hold" silently becomes
"morning entry". Every gross-per-trade curve in the first run of this sweep
was partly a time-of-day effect.

`fvg_ladder(max_entry_bar=16)` caps the signal bar for *every* hold, so the
ladder compares hold length alone. All of the following is inside RTH and
therefore tradeable under the Topstep 15:10 CT flat rule.

**FVG continuation, gap >= 5 pts, entries 09:30-11:00, matched window:**

```
hold      3       6      12      24      36      48      60
gross  +1.73   +4.41   +6.99  +10.05   +9.59  +13.61  +20.77
SE      2.23    3.13    4.32    5.77    6.47    7.43    8.36
net    -1.49   +1.19   +3.77   +6.83   +6.37  +10.39  +17.55
cost/gross  186%    73%     46%     32%     34%     24%     16%
IC     .0171   .0332   .0410   .0463   .0394   .0493   .0671
t_gross +0.77  +1.41   +1.62   +1.74   +1.48   +1.83   +2.49
```

Monotone in gross, in net, in IC and in t, with one dip at h=36. **Note the
SE row before reading anything into the shape of the curve**: the h=3 estimate
is 0.77 standard errors from zero, so its relative error is over 100%, and the
IC column's spread of 0.017-0.067 is about 1.5 standard errors — not
distinguishable from a constant IC. The monotonicity is suggestive; the
individual rungs are not separately measured.

**The net figure crosses zero between hold 3 and hold 6 and reaches +$17.55
per trade at hold 60.** That is the strongest per-trade economics anywhere in
this project. It is also **t = 2.49 against a ceiling of 3.01**.

## 48.4 So did the cost-amortisation prediction hold?

**Yes for profitability, no for detectability, and not for the stated
reason.**

Net edge per trade *does* improve monotonically with horizon on the best
family. But the mechanism is not amortisation — the zero-edge baseline in
§48.2 proves amortisation contributes exactly nothing. The mechanism is that
this particular signal's **gross edge grows with the horizon** while the flat
$3.22 does not. Cost stops mattering because the numerator got big, not
because the denominator did.

The contrast with a signal that scales the ordinary way makes this concrete.
Plain "which way has the morning gone" — same entry bar (11:00), no FVG
structure at all:

```
hold      3       6      12      24      36      48      60
gross  +4.22   +1.82   +6.76   +6.59   +6.88   +9.95  +11.56
net    +1.00   -1.40   +3.54   +3.37   +3.66   +6.73   +8.34
IC     .0514   .0177   .0503   .0389   .0329   .0407   .0392
t_gross +1.65  +0.57   +1.61   +1.25   +1.04   +1.28   +1.24
```

Net still turns positive and grows, because the cost is flat. But **t is flat
to falling** — 1.65 at h=3, 1.24 at h=60 — where FVG's runs 0.77 to 2.49.
The edge and the noise grow together here, so nothing becomes more visible.
That is the textbook fixed-IC case in §48.2's middle row.

Two signals, same instrument, same window, same cost. One gets more
detectable as the hold grows and one does not. **The difference in the t
profile is the observation worth keeping.**

A log-log fit puts FVG at `h^0.70` and morning momentum at `h^0.44` against
sqrt(h) = 0.50 and linear = 1.00, which would be a tidy way to say it. **Those
exponents are not reportable as findings.** They are seven-point fits over
nested (hence heavily correlated) exits, with no standard error, anchored on
an h=3 point that is under one SE from zero — taking the log of a number with
100% relative error gives a slope that could be almost anything. They are
recorded in `results/long_horizon.json` as point estimates and should be
treated as a hypothesis to test on future signals, not as a measurement.

Worth noting on its own: a rule as crude as "follow the morning" earns
+$8.34/trade net at a 5-hour hold and is positive at 6 of 7 holds. It is not
significant, but it is the same small continuation tilt research/47-the-guru-sweep.md §47.3 found
and could not collect at short holds — collected, at a long one.

## 48.5 Overnight: the equity anomaly does not show up here

**RESEARCH ONLY. Topstep requires flat by 15:10 CT, so nothing in this
section can be traded on the Combine or on a funded account. It is measured
because it is the single best-documented equity-index anomaly and because its
absence tells us where the drift lives.** Each night is used exactly once, so
these are non-overlapping by construction.

```
                        n     $/night      t_gross   sigma      years +
overnight (close->open) 1,031   +$7.29      +0.90    $260.5      3/4
intraday (open->close)  1,031   +$6.75      +0.57    $379.4      2/4
```

Over 1,031 nights the sample's total move splits **$7,514 overnight /
$6,954 intraday** — 52/48. In the Lou-Polk-Skouras result on cash equities
and ES, essentially *all* of the drift is overnight and the intraday
component is flat or negative. **On MNQ over 2021-2024 it is a coin flip**,
and neither leg is significant. Per year the overnight leg is +$18.4, -$30.9,
+$8.4, +$33.2 per night — 2022 negative and large.

None of the eight conditionings gets anywhere. The best is "gap after a
down close-to-close day", +$16.94/night at t = 1.25 on 472 nights, which is
the overnight-reversal story and is not distinguishable from noise. Fading or
following the prior day's direction into the gap is dead flat (|t| = 0.09).

**Roll-contamination check.** The continuous series is back-adjusted, but that
has to be verified rather than assumed, since unadjusted roll jumps would
manufacture exactly this kind of gap drift. Of the 15 largest absolute gaps,
5 fall in a quarterly roll week — above the ~12% base rate. Inspection shows
why, and it is not the roll: they are 2022-12-13 and 2022-09-13 and
2022-06-13 (CPI), 2024-09-19 (FOMC), 2022-03-09. The mid-month macro calendar
overlaps the roll window. The largest gap in the sample, -1,066 pts on
2024-08-05, is the yen carry unwind. Excluding roll weeks entirely:
n = 903, +$6.59/night, **t = 0.77** against 0.90 with them. Back-adjustment
confirmed working; the overnight null is not a data artifact.

One structural point worth recording: MNQ trades nearly 24 hours, so unlike
cash equities the "overnight" window here is itself continuously tradeable.
The mechanism usually offered for the equity overnight premium — risk borne
across a closed market, cleared in the opening auction — does not obviously
apply to a contract that never closes. A null is what that predicts.

## 48.6 Day-scale momentum and reversal: nothing, and the one near-miss dies

Formation over K ∈ {1,2,5,20} sessions, hold h ∈ {1,2,5,10,20} sessions,
entry at the session open. A momentum cell and its reversal cell are exact
mirrors, so each (K,h) is one two-sided trial, not two. **h > 1 crosses the
session boundary and is therefore research only.**

For h > 1 the overlapping pooled figure is reported for economics, and
inference comes from scoring **every start offset as its own disjoint
series** — entries h sessions apart, so no window is used twice — then
reporting the spread of t across offsets. That uses all the data without
overlap inflation.

Nothing passes. The two largest:

```
cell               pooled t   drift-removed t   non-overlap t   range over offsets
K=2  h=2            -2.18         -2.29             -1.54       [-1.72, -1.37]
K=20 h=20           -2.10         -3.24             -0.47       [-1.74, +0.65]
```

`K=20 h=20` is the only cell in the whole sweep that exceeds the ceiling on
any measure — drift-removed t = -3.24 against 3.01. It is an artifact of
overlap: 991 pooled observations built from 20-session windows contain about
50 independent draws, and scored on the 20 disjoint offset series the mean t
is **-0.47** with individual offsets running from -1.74 to +0.65. It is one
20-day-momentum-loses story told 20 times. Discarded.

The tradeable slice (h = 1) is flat everywhere: |t| ≤ 1.27 across all four
formation lengths, with 5-day formation the best at +$11.42/session gross,
t = 0.95.

## 48.7 Drift, and why sign-shuffling is the wrong control here

The index ran 15,141 → 22,087 over the sample: **$13.46 per session of
buy-and-hold drift**. At a 15-minute hold that is $0.26/trade and irrelevant.
At a full session it is four times the round turn. Any long-biased rule will
"work" at long horizons by capturing beta, so every cell in this note is
reported raw and drift-removed.

Drift removal has to be side-aware. The drift-neutral P&L of a trade is
`side·(move - mu)`, not `side·move - mu` — subtracting mu from a short *adds*
the drift instead of removing it. The first run of this sweep had that sign
error and reported 8 cells above the ceiling after "drift removal", all
spurious. Fixed, the correction is small everywhere (the leading cells are
50-53% long, so there is little beta to remove) and the count drops to 1.

`shuffled_control` from the bench is **not usable here**: flipping signs
destroys the long/short imbalance and therefore destroys the drift the cell is
capturing, so it tests the wrong null. The control used instead **circularly
rotates** the signal series against the return series and regroups by the
original session boundaries, preserving the long/short mix (hence drift), the
per-session trade counts (hence the clustering) and the autocorrelation of
both series, and destroying only the time alignment.

**And it turns out to add nothing, which is itself worth recording.** The
rotation null has mean ≈ 0 and **sd ≈ 1.00** on every leading cell. So
"outside the ±1.7 band" is exactly equivalent to "|t| > 1.7", uncorrected for
92 trials — it is not a survival, it is the t restated. What the control does
establish, legitimately, is (a) that `score()`'s per-session t is correctly
calibrated, with no residual clustering inflation left to correct, and (b)
that the raw t is not measuring drift, since the null preserves drift and
still centres on zero. Both were already implied by drift-removed t ≈ raw t
at 51% long, so the control confirms rather than adds.

The general lesson, which belongs next to research/46-the-cost-artifact.md: **a permutation control
whose null is N(0,1) is not evidence.** If the shuffled distribution has unit
variance, passing it is the same statement as the t-test, and the noise
ceiling is still the only thing standing between a number and a claim.

## 48.8 The leader, and why it is still not deployed

`fvg_cont gap>=5 hold=60` (research/40-fair-value-gaps.md's H6, at a 5-hour hold instead of 2):

```
886 sessions, 2,337 trades, +$20.77 gross / +$17.55 net per trade
$46.28 net per session, $<REDACTED> total over four years at one contract
t_gross = 2.49        ceiling 3.01

year   trades   sigma      gross      net       IC
2021      552   $254.7    +$7.63    +$4.41    0.0300
2022      667   $394.1   +$39.09   +$35.87    0.0992
2023      572   $248.2   +$18.21   +$14.99    0.0734
2024      546   $295.2   +$14.34   +$11.12    0.0486
```

Positive net in all four years, positive IC in all four years, monotone in
hold, monotone in gap threshold, survives the time-permutation control and
survives the entry-window confound. That is more structure than anything in
research/47-the-guru-sweep.md.

It still fails, for four reasons that should be stated plainly:

1. **t = 2.49 < 3.01.** After 92 trials here and ~4,150 across the project,
   this is what the maximum of noise looks like.
2. **2022 carries it.** IC ranges 0.030 to 0.099 — a 3.3x spread — and the
   high year is the high-volatility year. Four positive years are not four
   independent confirmations when one of them is 2x the others.
3. **2.6 concurrent positions.** 2,337 trades over 886 sessions, all in the
   same morning window and mostly the same direction. The per-session $46.28
   is earned on ~2.6 contracts of real exposure held five hours, not one.
   Under the Topstep drawdown and consistency rules (research/24-consistency-inverts-sizing.md, research/33-risk-overlays-and-runway.md) that
   is a materially different risk profile from the per-trade figure.
4. **It is in the discovery sample.** H6 was pre-registered in research/40-fair-value-gaps.md §40.4
   against data after 2026-09-06. Extending the hold from 24 to 60 bars after
   seeing that 60 is better is exactly the search this project keeps catching
   itself doing.

**Nothing deployed. Nothing in the live path changed.** H6 remains
pre-registered and unfunded; this note is evidence about *which hold* to name
in it. The block below is a **PROPOSAL for the project owner to ratify or
reject** — it is not adopted by writing it here. Registering it would add a
second trial against the future-data stream and would enshrine a hold that was
selected on the explore tranche, so it is a decision, not a finding. **The
original H6 at hold 24 stands as the current pre-registration either way.**

> **PROPOSED H6b — requires ratification, not adopted.** On MNQ RTH 5-minute
> bars, entering in the direction of a Fair Value Gap of >= 5 points with the
> signal bar in the first 17 bars of the session, and exiting 60 bars later,
> has positive expectancy net of the measured $3.22 round turn.
>
> **Test.** Data after 2026-09-06 only. **Decision:** t_gross per session
> > 3.0 AND n >= 300 sessions AND positive net in a majority of months.
> **Stop rule:** if n >= 300 sessions is not reached by 2027-06-01, report
> underpowered.
>
> Proposed because the hold was selected on the explore tranche and that must
> be declared before more data arrives, not after. The original H6 at hold 24
> is the weaker and cleaner claim and is unaffected.

## 48.9 What this adds to research/46-the-cost-artifact.md and research/47-the-guru-sweep.md

1. **The cost hurdle really does collapse with horizon** — 4.1% of a
   15-minute move down to 0.2% of a month. That part of the reasoning was
   sound and is now measured.
2. **Amortisation contributes nothing on its own.** Zero gross edge pays
   -$3.22 at every hold, flat. Net improves only when the gross edge itself
   grows with the horizon.
3. **Detection gets *harder* with horizon, not easier**, unless the edge
   scales faster than sqrt(h). The floor rises from $1.44 to $792. research/46-the-cost-artifact.md's
   $5.43 detection floor was a fact about the short horizon, and the fix is
   not simply to hold longer.
4. **How the edge scales with horizon is the thing to characterise** — and
   this sweep can show the contrast without measuring it precisely. FVG
   continuation's t climbs 0.77 → 2.49 across the ladder; morning momentum's
   sits flat at 1.2-1.7. Fitted exponents (`h^0.70` vs `h^0.44`) are recorded
   but carry no standard error and rest on an h=3 anchor under 1 SE from
   zero, so they are a **hypothesis for future signals, not a result**. The
   principle from §48.2 stands on the arithmetic regardless: choose the hold
   from the edge's scaling, not from the cost.
5. **research/47-the-guru-sweep.md's "real but unharvestable continuation tilt" is harvestable at
   a long enough hold** — +$17.55/trade net, positive every year — and is
   still not statistically established. Both halves of that sentence are
   load-bearing.
6. **The overnight anomaly is absent on MNQ.** 52/48 overnight/intraday
   split, t = 0.90, unchanged by excluding roll weeks. It could not have been
   traded on this account anyway.
7. **Day-scale momentum and reversal are flat**, and the one apparent
   exception is an overlap artifact that the non-overlapping offset scoring
   removes.
