# 72. PBO on the bracket selection — the one positive result, formally tested

2026-09-08 ~04:00 CT. The $120/$240 bracket is this project's main positive
output and it was chosen by sweeping nine configurations and taking the best.
That is exactly the procedure Bailey, Borwein, López de Prado & Zhu built the
**Probability of Backtest Overfitting** to police, and `harness/validation.py`
has had a CSCV implementation since August that this project never pointed at
its own recommendation.

## 72.1 Result

Nine bracket configurations, twelve interleaved period blocks of explore
sessions, performance metric = negative ruin (the quantity the choice was
actually made on), CSCV over all 8-choose-4 splits:

```
  pbo             0.0
  n_splits        70
  n_configs       9
  median_logit    2.197
  verdict         acceptable
  full-sample winner   $120/$240, mean ruin 4.2%
```

**PBO = 0.0.** In none of 70 in-sample/out-of-sample splits did the in-sample
winner fall below the out-of-sample median. The median logit of 2.197
corresponds to w = 0.90, i.e. the in-sample winner typically ranks 9th of 9
out of sample — it is usually the OOS winner too.

## 72.2 Why it is this clean, and what that distinguishes

This is not a marginal statistical edge that happened to survive. The
underlying ordering is arithmetic: a $20 stop resolves in 8 minutes, trades 47
times a session, and pays $3.22 each time; a $120 stop resolves in 106 minutes
and trades 3 times. That relationship does not depend on which sessions you
sample, so no split can reverse it.

**That is the real distinction this test draws.** Every directional result in
this project failed — 620 canon configs, the capacity-controlled GBM, OFI, the
cross-section, periodicity, the attention analogue. Those were attempts to fit
a statistical edge, and they did not survive their controls. The bracket result
is a **mechanical** finding about cost accounting, and it passes the formal
overfitting test with room to spare.

Worth stating as a general lesson: results that follow from arithmetic about
costs replicate; results that follow from fitting price history do not. Every
survivor in this project — the bracket, 1/ATR sizing, the frequency rule, the
instrument choice — is in the first category.

## 72.3 What PBO does NOT establish

It tests whether the **selection procedure** is overfit, not whether the
underlying model is right. Every number here inherits the ruin simulation's
assumptions: zero directional edge, i.i.d. resampled trades, a $2,000 MLL
checked between trades (research/54-not-losing.md §54.12 showed that understates by 1-5pp), and
a $3.22 cost. PBO cannot detect an error in any of those, because every
configuration shares them.

So: the choice of $120/$240 among the nine tested is sound. Whether $120/$240
is the right thing to do at all rests on the model, not on this test.

Trials: PBO is a re-analysis of the existing sweep, not new configurations.
Ledger unchanged at ~13,795.

## 72.4 Testing the claim in §72.2 instead of asserting it

§72.2 claimed "results that follow from arithmetic about costs replicate;
results that follow from fitting price history do not." That is testable with
the same machinery: run PBO on a DIRECTIONAL selection, matched on everything
else — same 12 period blocks, same 9 configurations, same CSCV splits.

Configs: momentum and reversal at lookbacks 6/12/24/48 bars, hold 12, plus
always-long. Metric: gross P&L.

```
                                    PBO   median logit   verdict
bracket sweep    (mechanical)      0.00          2.197   acceptable
directional sweep (fitted)         0.41          0.405   concerning
```

**Selecting among directional rules by in-sample performance lands below the
out-of-sample median 41% of the time.** The median logit of 0.405 corresponds
to w = 0.60 — the in-sample winner typically ranks barely above the middle out
of sample, against 0.90 for the bracket sweep. Random selection would give
PBO 0.50 and w 0.50; directional selection here is only marginally better than
picking blind.

The claim holds, on matched machinery, with the only difference being what the
configurations are made of.

### The winner is also a good illustration on its own

Full-sample best is momentum-48 at **+$<REDACTED> gross** — a large, encouraging
number, and exactly the kind that gets built into a strategy. It takes roughly
39,000 trades to earn it. At the measured $3.22 round turn that is about
**$<REDACTED> of cost**, for a net near **-$<REDACTED>**.

So the directional sweep produces a winner that is (a) selected by a procedure
PBO rates as barely better than random, and (b) catastrophically negative once
the cost that the selection metric ignored is applied. Both failures are
present simultaneously and neither is visible in the gross number.

Trials: 9 directional configs. Ledger ~13,804.

## 72.5 CORRECTION — PBO would NOT have caught this project's own dead candidate

§72.2 claimed a clean split: mechanical results replicate, fitted results do
not, evidenced by bracket PBO 0.00 against generic-directional PBO 0.41. That
framing is **wrong**, and the test that breaks it is the obvious one I should
have run first — PBO on the volume-momentum family, the rule the bot was
actually built on and which four independent tests eventually rejected.

```
                                       PBO   median logit   verdict
bracket sweep       (mechanical)      0.00          2.197   acceptable
generic directional (fitted)          0.41          0.405   concerning
VOLUME-MOMENTUM     (fitted, DEAD)    0.01          1.792   acceptable
```

**PBO 0.01. "Acceptable." The same verdict as the bracket.** Running this test
in August would have given the volume-momentum signal a clean bill of health.

## 72.6 Why, and what PBO actually measures

The difference is not mechanical-versus-fitted. It is **how correlated the
configurations in the family are.**

The generic sweep contained momentum AND reversal rules — configurations with
opposite signs. An in-sample winner from that set can and does flip out of
sample, so PBO is high. The volume-momentum family is twenty variations of one
idea, differing only in threshold and hold; they are near-copies of each
other, so whichever wins in sample usually wins out of sample too, and PBO is
low **regardless of whether any of them makes money.**

> **A family of highly correlated bad strategies scores well on PBO.** The test
> asks whether your selection among candidates generalises, not whether the
> candidates are any good.

And critically for this project: **PBO here was computed on GROSS P&L, so it
cannot see cost at all.** The volume-momentum full-sample winner is
mult 1.2 / hold 24 at **+$<REDACTED> gross** — and that family's dominant failure
was never selection instability. It was research/46-the-cost-artifact.md's cost artifact: gross is
approximately zero and the fee is the loss.

## 72.7 What this actually establishes

PBO is real and worth having, and it did the job it can do — §72.4's generic
sweep is genuinely a bad selection procedure and PBO said so. But:

**This project's dominant failure mode is cost, and PBO is orthogonal to it.**
No amount of cross-validated selection discipline would have caught the volume
signal, the FVG result, or the 620-config canon, because those did not fail by
selecting the wrong configuration. They failed because the whole family sits
below the fee.

The research/72-pbo.md §72.2 sentence should be read as: results that follow from cost
arithmetic replicate, and results that follow from fitting price history are
**not distinguished by PBO**. The thing that actually separated them in this
project was always scoring on NET, per session, against a measured cost —
research/46-the-cost-artifact.md, not Bailey et al.

I published the overclaim at 04:00 and refuted it at 04:29. Recording both.

Trials: 20 volume-momentum configs. Ledger ~13,824.

## 72.8 Scoring PBO on NET does not fix it either

The obvious repair for §72.6 is to run PBO on net rather than gross, so the
fee enters the selection metric. Same 20-config volume-momentum family:

```
  metric    PBO  median logit        verdict
   gross   0.01         1.792     acceptable
     net   0.09         1.163     acceptable
```

**Still acceptable.** Charging the fee moves PBO from 0.01 to 0.09 and changes
nothing about the verdict, because PBO compares configurations *to each other*.
If every candidate is bad in the same way, the ranking stays stable and the
test stays quiet.

> **PBO cannot detect that an entire family is worthless.** It is a test of
> selection, and selection is not this project's failure mode.

## 72.9 A number in that run I am NOT reporting at face value

The net-scored run shows the family's best config at **+$<REDACTED> net** with 9
of 20 configs net-positive, which reads like a contradiction of the project's
rejection of this signal. It is not, for two reasons, and both matter more
than the number.

**Overlapping positions.** The sweep enters at every qualifying bar with a
24-bar hold, so positions stack:

```
mult 1.2, hold 24:  4 signals/session
  max concurrent open positions: mean 4, max 10
  the account has $154.58 of room and permits about 5
```

The P&L assumes up to ten simultaneous one-lot positions. That is not a
strategy this account can run, and the summed P&L of overlapping trades is
also the clustering error research/46-the-cost-artifact.md was written about.

**Explore-positive was never in dispute.** research/27-tranche-correction.md recorded the corrected
volume-momentum headline as net +3.66/trade, n=1,387, t=+2.55 on explore. Mild
explore profitability is what an explore-fitted rule looks like. It was
rejected because t=+2.55 does not clear the 3.13 noise ceiling for the 649
trials spent on that line, and because validate (+1.01) and vault (+0.60)
did not hold up — neither of which PBO measures.

So the honest statement: the family is mildly positive in-sample, on
unrunnable overlapping positions, and fails on significance and out-of-sample
— and **PBO says "acceptable" to all three**.

Trials: 20 configs re-scored on net (same family, not new). Ledger ~13,824.

## 72.10 What WOULD have caught it: DSR

`harness/stats.py` has had Bailey & López de Prado's Deflated Sharpe Ratio
since August, alongside PBO, and it was never pointed at the volume-momentum
signal either. Scored the research/46-the-cost-artifact.md way — one observation per session, net:

```
  n_trials assumed   sharpe      DSR          verdict
                 1    0.035    0.877  not established
                20    0.035    0.211  not established
               649    0.035    0.019  not established
            13,824    0.035    0.002  not established
```

**DSR flags it at every trial count, including n_trials = 1.** At the honest
649 trials for the short-horizon line it reads 0.019 against a 0.95 threshold
— a 2% chance the Sharpe is genuine. At the full project ledger, 0.002.

It fires even with no selection correction at all because the per-session
Sharpe is 0.035, which is simply too small for 1,032 observations to
establish. **The signal was never strong enough, independent of how many
things were tried** — and the trial correction then buries it.

## 72.11 The completed map

Five ticks on this thread produce one usable result: the two tools do
different jobs and only one of them addresses this project's failure mode.

```
claim type                  right tool     did it catch volmom?
edge / return series        DSR            YES — 0.019 at honest trials
selection among configs     PBO            NO  — 0.01, "acceptable"
cost / mechanical           neither        n/a, it is arithmetic
```

**PBO answers "did I pick the right one from this set". DSR answers "is any of
this real given how hard I looked".** This project kept failing the second
question and never asked either formally until tonight.

Standing recommendation: **run DSR on every edge claim, scored per session on
net, with the honest project-wide trial count.** It is one function call, it
would have closed the volume-momentum line in August rather than after four
independent tests, and it costs nothing.

DSR does NOT apply to the surviving results — the bracket, 1/ATR sizing, the
frequency rule — because those are not return series. They are statements
about ruin and cost arithmetic, and their validation is PBO (§72.1, clean) and
replication across resolutions (research/58-brackets-resolved.md), not DSR.

Trials: DSR is a re-analysis. Ledger unchanged at ~13,824.
