# 73. The DSR gate, and a line I am not going to cross with it

2026-09-08 ~05:30 CT. `dsr_gate.py` built (research/72-pbo.md §72.10-72.11) and wired
into the promotion path. Two things came out of testing it, and the second is
a discipline question about my own addition.

## 73.1 It agrees with every verdict the project reached the hard way

Explore, per session, on net, at the honest 13,824 trials:

```
                             claim   sharpe      DSR   gate              known verdict
    volume-momentum (H0, bot rule)  +0.0241   0.0006   NOT ESTABLISHED   DEAD research/27-tranche-correction.md
      FVG continuation gap>=5 (H6)  +0.0008   0.0000   NOT ESTABLISHED   prior 15-20%
             ATR>=2 momentum (H7b)  +0.0189   0.0004   NOT ESTABLISHED   low prior
```

Three for three, and the ordering matches the priors: FVG has the smallest
explore Sharpe (+0.0008, indistinguishable from zero) and the lowest DSR,
consistent with research/52-fvg-cross-instrument.md's downgrade.

## 73.2 Neither collecting hypothesis can reach the bar

Required per-session Sharpe to hit DSR 0.95, by sample size and trial count:

```
  trials  sessions  required sharpe   observed on explore
     500        60            0.631            +0.0008     H6 at its n=500
     500        40            0.818            +0.0189     H7b at its n=500
  13,824        60            0.754            +0.0008     H6
  13,824        40            0.981            +0.0189     H7b
  13,824       250            0.357                  -     a full year
```

**H6 would need roughly 900x its explore Sharpe. H7b roughly 50x.** Even a
full year of sessions demands 0.357 against observed values near zero. The
required effect is not marginally out of reach; it is orders of magnitude out
of reach, and no plausible out-of-sample surprise closes that.

## 73.3 The line — I am NOT applying this gate to H6 or H7b

The obvious move is to close both hypotheses now on §73.2 and save the
collection. **I am not doing that, and the reason matters more than the
saving.**

The DSR gate is **my addition, made tonight, after both hypotheses were
registered.** Their pre-registered rules are what they are: H6 requires
monotone net edge across three holds with t_gross>3.0 at hold 60; H7b requires
t_gross>3.0 and positive in a majority of years. Adding a new and stricter
condition to a live registration, after seeing that it cannot be met, is
exactly what I declined to do on 2026-09-07 when research/52-fvg-cross-instrument.md recommended bolting
a cross-instrument condition onto H6 — and exactly what research/62-h2-unreachable.md §62.4
refused when H2 turned out unreachable.

A criterion that can be tightened mid-flight is not a criterion. It does not
become one because the tightening is well-motivated, and "well-motivated" is
how every such change is described by the person making it.

So:

- **H6 and H7b are decided by their registered rules, unchanged.** The DSR
  figures above are a PRIOR, recorded, not a verdict.
- **The gate binds every hypothesis registered from now on**, at registration
  time, where it belongs — including the reachability check in §73.2, which
  should be run BEFORE registering rather than after (research/62-h2-unreachable.md §62.6, same
  lesson in a new place: verify the bar can be cleared before waiting on it).

## 73.4 What §73.2 is genuinely good for

Not for closing live hypotheses — for **never registering their like again**.
Any future edge claim can be checked in one line, before any data is
collected, against the question "what Sharpe would this need, and is that
remotely plausible?" H6 and H7b would both have failed that check at
registration. That is the finding: not that they are dead, but that they were
registerable at all.

Trials: reachability arithmetic, no new configurations. Ledger ~13,824.

## 73.5 The uncomfortable one: search is self-limiting

`dsr_gate.feasible()` built and applied to this project's own history:

```
                  hypothesis  sessions  req SR   exp SR   short          verdict
          H0 volume-momentum     1,032   0.175  +0.0241      7x  DO NOT REGISTER
         H6 FVG continuation        60   0.754  +0.0008    942x  DO NOT REGISTER
         H7b ATR>=2 momentum        40   0.981  +0.0189     52x  DO NOT REGISTER
    hypothetical strong edge       250   0.357  +0.4000      1x     REGISTERABLE
```

It discriminates — it is not a rejector. But look at what "REGISTERABLE"
costs. Required per-session Sharpe over a full year, as a function of trials
already spent:

```
 trials spent  required per-session SR   ~annualised
            1                    0.105          1.65
           10                    0.205          3.25
          100                    0.267          4.22
          649                    0.305          4.83
        5,000                    0.341          5.39
       13,824                    0.357          5.65
       50,000                    0.377          5.95
```

An annualised Sharpe of 2 is an excellent strategy. 3+ is rare. The best
public track records sit near 1-2 over decades.

**At 13,824 trials this project now requires an annualised Sharpe of about 5.6
over a full year to establish anything.** That is not a bar real strategies
clear. The search has spent its own capacity to prove things.

### This is not an artifact, it is the correct accounting

The bar is high because the honest question is "given that I looked 13,824
times, how surprised should I be by the best thing I found?" — and the answer
is genuinely "not very". Nothing is wrong with the arithmetic. What it says is
that **a project cannot sweep its way to a finding**, because every sweep
raises the threshold for every future claim, and the threshold rises faster
than any real edge grows.

Note the shape: 1 -> 10 trials costs 1.6 annualised Sharpe points, while
13,824 -> 50,000 costs 0.3. **The damage is done early and cheaply.** By the
first hundred configurations the bar is already 4.2, past what most real
strategies achieve. This project passed that point sometime in August.

### What follows

`hypotheses.py` already says it: "Ceiling for a NEW pre-registered single
test: 1.96." That line was written as bookkeeping and is actually the whole
strategy. A single pre-registered hypothesis, tested once, carries a trial
count of one and needs an annualised Sharpe near 1.65 — a bar a real edge
could clear.

**The only remaining way this project can establish anything is to stop
searching and test one thing, once.** Every additional sweep is not merely
uninformative; it actively destroys the ability to believe the next result.
