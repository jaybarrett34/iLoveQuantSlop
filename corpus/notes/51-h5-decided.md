# 51. H5 decided — FAIL

2026-09-07. **H5 FAILS the pre-registered rule.** Fading the trailing
20-second order-flow imbalance on MNQ produces `t_gross = +1.01` at a 30-second
hold and `t_gross = +0.60` at 60 seconds, against a required `t > 3.0`. The
n threshold was met (2,078 and 1,051 non-overlapping intervals, against 500
required) and the sign-shuffled control was not survived at either horizon:
the shuffled max was +3.65 and +3.37, both far above the observed statistic.
Two of the three conditions in the rule fail. Gross edge is **+$0.29/trade at
30s and +$0.32/trade at 60s** against a $3.22 round turn — the signal is worth
about a tenth of the fee. Recorded as failed. Not retried with adjusted
parameters. The frozen bot rule is unchanged.

Spec was frozen to `results/h5_decision.json` before any statistic was
computed; that file now carries the full output.

## 51.1 The data was a third dead, and nobody was counting

The registry reported 86,009 collected snapshots. That number is wrong in a
way worth writing down, because collection continues to 2026-11-01.

`depth_recorder.py`'s SignalR auto-reconnect gave up mid-session on **three of
the four recording days**, and the recorder went on writing one snapshot per
second of a **frozen book** for hours afterwards. The `events` counter — which
is cumulative, because `self.n` is never reset in `snapshot()` — simply stops
advancing. On 2026-09-07 the frozen book was also *crossed* (bid 29606.50, ask
29604.50, unchanged for three hours), which is what made it visible at all.
On 09-02 and 09-03 the frozen book was well-formed and would have passed a
`crossed` check silently.

```
day        raw     dead-feed onset ET   dead rows   live rows   note
20260902  21,733   13:56:05                 7,257     14,458
20260903  22,069   12:26:52                12,364      9,687
20260904  21,079   —  (clean all day)           0     21,061
20260907  21,092   13:00:01                 9,757     11,315    Labor Day, 13:00 close
                                          -------    --------
                                           29,378      56,521   65.7% live
```

09-01 (36 rows) is excluded by the registration as the discovery sample.
Two isolated locked-book snapshots inside 09-07's live segment were dropped.
After cleaning: **0 crossed, 0 duplicate timestamps, 0 gaps > 2s**, median
inter-snapshot spacing 1.07–1.14s. Note that spacing: 20 rows is not 20
seconds, so the trailing window is computed by wall clock, not by row count.

**RTH fraction: 97.5% of raw rows, 97.8% of live rows.** The recorder runs
09:25–16:05 ET, so it brackets the 09:30–16:00 cash session almost exactly.
The flip side is that there is **zero overnight coverage** — nothing here says
anything about ETH.

Also noted while in the data: `traded_vol` is not contract size (760,175 on
989 trades; ~1,500 on a single trade). It was not used.

**Action needed before 2026-11-01:** the recorder needs a stale-book watchdog
— if `events` does not advance for 60 seconds, log it, stop writing, and
re-subscribe. Two-thirds of a day's file being frozen padding is the kind of
thing that silently halves an n and deflates a variance.

## 51.2 Method

Signal: `OFI20(t)` = sum of the per-snapshot `ofi` field over `(t−20s, t]`,
wall clock, requiring a full window inside a live segment. FADE takes
`−sign(OFI20)`; intervals with `OFI20 == 0` exactly are skipped. Return is
`(mid at first row with ts ≥ t+H) − mid(t)`, times $2/point, requiring that
row within 2.0s of the target. No window crosses a day boundary or a
truncation point.

**Independence unit: non-overlapping intervals**, walked forward from each
segment start so that entry(k+1) ≥ exit(k). The research/46-the-cost-artifact.md standard — one
observation per session — is unavailable here: there are four sessions. The
non-overlapping walk is also the literal reading of "n ≥ 500 **intervals**"
in the registration. A circular block bootstrap (block 300 observations
≈ 330s, 5,000 reps) on the full overlapping 1-second series is reported as a
cross-check. Significance is on GROSS; the $3.22 enters the decision line
only.

The registration says "30–60 seconds", which is a genuine ambiguity. To stop
it becoming a degree of freedom, PASS was pre-committed to require the rule to
hold at **both** H=30 and H=60. H=45 is a diagnostic only.

## 51.3 The result, both directions

```
H     n      FADE gross/trade   t_gross    FOLLOW t   block-boot t   net (fade)
30s  2,078        +$0.287        +1.01       -1.01        +1.96        -$2.93
45s  1,395        +$0.920        +2.21       -2.21        +1.65        -$2.30   (diagnostic)
60s  1,051        +$0.316        +0.60       -0.60        +1.68        -$2.90
```

**The mirror is exactly the negative.** On this scoring the FOLLOW direction is
the arithmetic sign-flip of FADE — same intervals, same returns, `t` negated,
nothing else changes. So there is no separate "follow it instead" result to
report: the data contains a small positive fade tilt at every horizon, and it
is nowhere near the threshold. The contemporaneous-leakage worry from
research/39-order-flow-and-the-reversal-thread.md §39.1 cannot arise in this design at all: the signal window is
`(t−20s, t]` and the return runs from `t` forward, so the two are disjoint by
construction. The mirror's sign is therefore not evidence about leakage.

The block bootstrap on the overlapping series runs 0.9 higher than the
non-overlapping t at 30s and 1.1 higher at 60s. It uses a different and larger
sample (every 1-second start, 56,140 intervals, rather than a phase-0
subsample of 2,078), so its mean differs too: +$0.335 against +$0.287. Because
a too-short block would understate the standard error, the H=30 cross-check was
re-run at block lengths of 100 / 300 / 600 / 1,200 / 2,400 observations
(≈112s to ≈2,688s): `t_equiv` = 2.02 / 1.95 / 2.07 / 2.12 / 2.23. It is flat
to slightly *rising* in block length, so the standard error is not understated
by the block choice and the cross-check is honest as reported. It is also the
one estimator here with no shuffle calibration behind it, and it does not
change the verdict — neither basis approaches 3.0.

Per day, non-overlapping fade t:

```
H     09-02    09-03    09-04    09-07
30s   -0.91    +0.13    +1.97    +1.52
45s   +0.36    +0.20    +3.41    -0.07
60s   +1.93    -0.89    +0.12    +0.08
```

Nothing is stable across days. The single largest cell in the whole table —
H=45 on 09-04, t=+3.41 — is one session, and it is what drags the pooled H=45
diagnostic to +2.21. Excluding the Labor Day half-session (a sensitivity, not
a variant) changes nothing: t = +0.71 / +2.27 / +0.59 at 30/45/60.

## 51.4 The sign-shuffled control

10,000 draws, each multiplying every non-overlapping interval's return by an
independent random ±1 and recomputing t.

```
H     observed t   shuffled max   shuffled p95   shuffled SD   one-sided p   survives?
30s      +1.01         +3.65          +1.66         1.002        0.157         NO
45s      +2.21         +3.30          +1.67         1.013        0.015         NO
60s      +0.60         +3.37          +1.65         0.999        0.277         NO
```

Two things to note. First, **the shuffled SD is 1.00 at all three horizons**.
The t-statistic is properly calibrated here — no heavy-tail inflation, which is
not something to assume with 1-second futures returns. Second, the shuffled
*max* over 10,000 draws sits at 3.3–3.6, which is a useful calibration of the
registered threshold: with a calibrated null, t > 3.0 is about the 1-in-740
point, so 10,000 draws should top out somewhere in the mid-3s, and they do.
The bar was set about right, and the observed statistics are nowhere near it.

## 51.5 The cost-to-move ratio, which is the real story

```
H     mean |Δmid|   in points   cost as % of the average move   gross edge / cost
30s      $8.85        4.43 pt              36.4%                     0.09
45s     $10.69        5.35 pt              30.1%                     0.29
60s     $12.12        6.06 pt              26.6%                     0.10
```

The $3.22 round turn is **1.61 MNQ points**, and the average absolute 30-second
move is 4.43 points. So a coin-flip entry at this horizon pays away between a
quarter and a third of the typical move before any question of direction
arises. In units of the return distribution's own standard deviation
(back-solved from the JSON: $13.00 at H=30, $17.20 at H=60):

```
H     return sd   cost as sd   measured fade tilt as sd
30s     $13.00       0.248              0.022
60s     $17.20       0.187              0.018
```

To be worth trading, a signal has to move the *conditional mean* by a fifth to
a quarter of a standard deviation on every single trade. The measured tilt is
about 0.02 sd — an order of magnitude short.

This is the same arithmetic as research/44-volatility-microstructure.md §44.4 (gross tilt $2.49 vs $3.22 cost)
and research/46-the-cost-artifact.md §46.5, arriving one horizon shorter and one order of magnitude
worse. The user's own trades that motivated H5 were held 20–40 seconds, which
is exactly the band where this ratio is at its most punishing.

## 51.6 What this does and does not settle

It does **not** say the user's $328 was luck. It says the *mechanical* version
of what they were doing — fade the trailing 20-second book imbalance, hold
30–60 seconds — has no measurable edge on four sessions of true book data.
That agrees with `microscalp_lab.py`'s 81-configuration sweep in research/39-order-flow-and-the-reversal-thread.md §39.5
(every one lost; gross edge $0.29 against $3.22 — coincidentally the same
$0.29, though that sweep faded a *price* extreme on bars rather than OFI from
the book, so it is a consistent result and not a replication). The discretion they described is still unmodelled, and this
result cannot distinguish their skill from a good afternoon. That question is
now open with one candidate mechanism eliminated rather than zero.

It is also worth restating what research/39-order-flow-and-the-reversal-thread.md §39.4 said before the data existed:
short-horizon reversal is crowded and well known, and if it paid $3.22 a
round turn at 40 seconds on MNQ it would not still be there. The
pre-registration predicted its own outcome. That is what it is for.

Caveat on power: four sessions is a small window on a live-recorded effect,
and the honest statement is that this rules out an edge large enough to matter
at this cost, not that OFI carries no information at all. But the cost-to-move
ratio in §51.5 means the edge that *would* matter is a large one, and a large
one would have shown up in 2,078 intervals.

## 51.7 Side question: does OFI predict MAGNITUDE?

Not part of H5. The project's one robust result (research/44-volatility-microstructure.md §44.7, research/50-working-backwards.md) is
that |move| is predictable at OOS R² ≈ 0.12 while signed return is ≈ 0.000.
Target here is `|ret_H|` in dollars on the same non-overlapping sample.
Baseline `[1, trailing-20s mid range]`; augmented adds `|OFI20|`. OOS by
leave-one-day-out, four folds.

```
H     range only   |OFI20| only   both     incremental
30s     +0.142        -0.004      +0.137     -0.005
45s     +0.145        +0.001      +0.140     -0.006
60s     +0.171        -0.007      +0.172     +0.001
```

**OFI adds nothing to magnitude.** The trailing-range baseline replicates the
research/44-volatility-microstructure.md result cleanly — OOS R² 0.14–0.17 at a 30–60 second horizon, from
1-second book data, against 0.12 from 5-minute bars — which is a genuinely
useful independent confirmation that the magnitude effect is real and scale-free
down to seconds. But `|OFI20|` on its own has OOS R² of approximately zero, and
adding it to the baseline moves nothing outside noise. Per-fold the augmented
model is worse than baseline on three of four folds at H=30.

In-sample correlations say why. `|OFI20|` is correlated 0.39-0.43 with the
trailing range — related, but not the same variable — while its own
correlation with `|move|` is only 0.09-0.10, against 0.34-0.39 for the range.
So `|OFI20|` does carry a trace of magnitude information (r ~ 0.09, R^2 ~ 0.01
in sample), and essentially all of it is already in the range. Out of sample
the trace does not survive.

So the magnitude channel remains the one thing that works in this project, and
the order book does not improve it.

## 51.8 Registry

H5 → `stage="DECIDED: FAIL"`. Per the registry's own rule, a hypothesis that
fails is recorded as failed and is not retried with adjusted parameters. The
depth recorder keeps running — the data is worth having for the magnitude
work in §51.7 — but no H5 variant is registered.

Reproduce: `h5_decide.py` (seeded, deterministic; needs numpy, newly added to
the venv). `results/h5_decision.json` carries the frozen spec, the integrity
table, every statistic above, and the shuffle and bootstrap parameters.
