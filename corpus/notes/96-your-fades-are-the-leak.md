# 96. The leak is the fades — and it is discernment, not momentum

2026-09-09. "Backtest all my winners and losers to identify WHERE my entry
points are, and where my discernment is weak." `trade_forensics.py`: 536
reconstructed round turns, each entry joined to its 1-minute bar context, eight
PRE-REGISTERED features against **net per contract** (research/92-it-was-never-the-hold.md §92.3 — raw
dollars just re-measure size), with a family-wise permutation null.

**This is the first non-null result in the project that has survived its own
robustness battery.**

## 96.1 The result

| feature | rho | t |
|---|---:|---:|
| **traded WITH the last 5 bars** | **+0.174** | **+4.09** |
| bought strength / sold weakness | +0.164 | +3.85 |
| entry-bar volume / 20-bar mean | +0.098 | +2.29 |
| 15-bar range at entry | +0.042 | +0.96 |
| position size | +0.028 | +0.66 |
| side (long vs short) | — | -0.63 |
| minutes into session | -0.002 | -0.05 |
| clock hour | -0.002 | -0.05 |

Family-wise permutation null, 5,000 shuffles of the P&L: observed max |t| =
**4.09**, null median 1.62, 95th 2.67, max 4.02. **Family-wise p = 0.000.**

The top two features correlate at rho = +0.467, so this is **one** finding, not
two: trading with the immediate move rather than against it.

| | n | win% | avg win | avg loss | mean/ct |
|---|---:|---:|---:|---:|---:|
| WITH trend | 281 | **50.9%** | **$12.80** | -$10.24 | **+$1.49** |
| AGAINST | 255 | **36.9%** | $6.19 | -$9.96 | **-$4.01** |

A 14-point hit-rate gap and winners twice the size. Median hold is 17s vs 16s,
so it is not exit management.

## 96.2 Robustness — everything that killed research/83-holding-time.md, applied here

| check | result |
|---|---|
| drop-the-tail (100/99/95/90th pct) | rho +0.174 / +0.169 / +0.195 / +0.164 — **survives** |
| size = 1 only | rho +0.201, p = 0.0001, n = 383 |
| by day (4 sessions >= 25 trades) | +0.046, +0.207, +0.280, +0.175 — all positive, not one session |
| is it revenge trading? | Spearman(prior loss, with-trend) = +0.023, p = 0.60 — **no** |
| tilt at all? | after a loss -$1.38 vs after a win -$2.03, t = +0.47 — **no tilt** |
| control for prior outcome (2x2) | after LOSS: +0.77 vs -3.72; after WIN: -0.06 vs -4.13 — holds in both |
| cost artefact? | gross gap +$5.49 = net gap exactly; cost is constant per trade |

**The one failure:** account 90000001 (n = 171) shows rho = **-0.026, p = 0.74**.
Account 90000002 (n = 331) carries it at +0.225. It does not replicate across
both accounts, and that is the honest ceiling on this result.

## 96.3 It is NOT market momentum — the decisive test

If the edge were short-term momentum, a mechanical rule would show it.
"Trade with the last 5 bars", 21,423 trades over 400 explore sessions:

| hold | gross/contract | win% | net t |
|---:|---:|---:|---:|
| 1m | +$0.112 | 49.1% | -8.92 |
| 5m | -$0.007 | 49.4% | -5.61 |
| 15m | +$0.700 | 50.4% | -1.69 |
| 30m | +$0.597 | 50.7% | -1.38 |

Gross is ~zero and the fade is its exact mirror. **There is no momentum to
harvest.** So the user's +$5.49/contract gap cannot be the trend itself.

**It is selection.** The discriminating variable is not the direction of the
last five bars — mechanically that is a coin. It is *which* setups get taken.
When this trader goes with the move they pick well; when they fade, they pick
badly. The trend flag is a marker for the two populations, not the cause.

## 96.4 What is actually actionable

- **The fades are the leak.** -$4.01/contract over 255 trades. Removing them
  entirely turns -$1.13/contract into **+$1.49**.
- **It cannot be automated as "trade with the trend."** 96.3 rules that out —
  a mechanical version is a coin and the fee eats it.
- **It is a filter on your own behaviour, not a signal.** The usable form is:
  when the setup you like is a fade, that is the one to skip.

## 96.5 What would make this real, and why it is not yet

n = 536 over six sessions, one of two accounts, in-sample. It has survived
every retrospective check available, which is exactly the state research/20-optional-stopping-ceiling.md's best
claim was in before it turned out to be permanently undecidable (research/85-the-best-claim-is-untestable.md).

**The only honest confirmation is forward.** Tag each entry with-trend or fade
at the moment of entry, log it, and check after 100 more trades. `now.py`
already computes the 5-bar context; recording the flag is a one-line change.
Nothing here should be sized up before that.

---

## 96.6 "So should I focus on going WITH trend?" — only half of that

Asked 2026-09-09. The two halves are not equally supported and conflating them
is expensive.

**SUPPORTED — stop fading.** The fade population is measured at -$4.01/contract
over 255 trades. Dropping it:

    trades          536 -> 281      (-48%)
    net/contract  -$1.13 -> +$1.49
    total-equiv   -$603.92 -> +$417.68

**NOT SUPPORTED — take MORE with-trend trades.** §96.3 showed mechanical
with-trend is a coin (+$0.11/contract gross over 21,423 trades). The user's own
with-trend trades ran **+$2.71** gross. The difference — **+$2.60/contract** —
is *selection*, and it lives only in the trades they actually chose. Marginal
with-trend trades they would otherwise have skipped are drawn from the
mechanical distribution, not the selected one. Adding them dilutes toward the
coin and pays the fee to do it.

**Filters subtract. They do not license addition.** That is the whole rule.

## 96.7 The "stronger trend is better" gradient does NOT hold

Spearman on signed trend magnitude reads rho = +0.222 (p < 1e-4), and within
with-trend trades rho = +0.210 (p < 0.001). Both say "gradient". The buckets
say otherwise:

| signed 5-bar move (pts) | n | mean/ct | win% |
|---|---:|---:|---:|
| -99 .. -8 | 135 | -4.07 | 34.8 |
| -8 .. -3 | 84 | -4.23 | 34.5 |
| -3 .. 0 | 33 | -2.86 | 48.5 |
| 0 .. 3 | 46 | +5.52 | 41.3 |
| **3 .. 8** | **83** | **-3.28** | **39.8** |
| 8 .. 99 | 152 | +2.87 | 59.9 |

**The 3-8 point bucket is negative**, which a monotone gradient forbids, and the
+5.52 bucket wins only 41% of the time — a handful of large winners, not a
reliable regime. The rank correlation is carried by the two extreme buckets
while the middle is non-monotonic noise.

This is the same lesson as research/89-yesterday-does-not-pick-a-side.md: a significant rank statistic over a
non-monotonic response is a shape artefact. **Use the binary flag. Do not build
a trend-strength filter on this.**

## 96.8 Why the conclusion converges with everything else

Cutting fades removes **48% of all trades**. Trade count is the one lever in
this project with a measured sign (research/87-geometry-is-frequency.md: geometry sets frequency, and P&L
~ count x cost). So the behavioural filter and the cost arithmetic point at the
same action from opposite directions, which is the only kind of agreement here
that has ever meant anything.
