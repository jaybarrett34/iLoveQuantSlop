# 84. Auditing the corpus against its own standards

2026-09-08 ~20:40 CT, working unattended. 86 notes, 15,027 lines. Today
produced three retractions of my own work (research/78-the-visual-guide.md charts 4/5/6, research/83-holding-time.md
entirely, the 1.5K floor assumption), so the question is what else is wrong.

## 84.1 The principle that makes this tractable

A fragile statistic is dangerous when it supports a **positive** claim and
mostly harmless when it decorates a **null**. research/83-holding-time.md was fragile and
positive, so it was wrong in a way that could have cost money. So the audit
goes after positive claims first and ignores decoration on negatives.

Worked example: research/49-cross-sectional.md s49.4 reports `corr(|Δβ|, mean t) = +0.51` across
**six pairs**. A Pearson correlation on n=6 is exactly the class of statistic
retracted in research/83-holding-time.md s83.5. But it is explicitly labelled "Corroborating:",
the conclusion is carried by a direct hedge test (MNQ/MES falls from t=+2.96
to t=+0.11 once Δβ is removed), and the conclusion is negative. **Not load
bearing. Should carry an n=6 label; does not change anything.**

## 84.2 The two claims oco.py actually rests on — both SURVIVE

Standing rule from research/83-holding-time.md s83.5 applied: Spearman and drop-the-tail beside
every Pearson.

**Range prediction (research/81-yesterday-tells-you-one-thing.md):**
```
predictor          Pearson   Spearman   drop top5%    p(spearman)
yesterday           +0.388     +0.386      +0.358      9.9e-37
5-day mean          +0.523     +0.538      +0.500      1.2e-75
20-day mean         +0.473     +0.496      +0.466      6.6e-62

yesterday only    OOS R2 +0.0709   excl. top-5% days  -0.0458
5-day mean        OOS R2 +0.2312   excl. top-5% days  +0.1475
```
Pearson and Spearman agree to three decimals — not an outlier artifact.
**New finding: the single-day predictor is outlier-driven and goes NEGATIVE
out of sample once the largest 5% of days are removed.** The 5-day mean holds
at +0.1475. That is a better justification for the choice than the one given
in research/81-yesterday-tells-you-one-thing.md, which picked it on raw OOS R2 alone.

**Magnitude vs direction (research/44-volatility-microstructure.md, 50, 51):**
```
n = 64,870 5-minute bars, 998 explore sessions
  |move| (MAGNITUDE)       walk-forward OOS R2 +0.1441   folds +0.183/+0.139/+0.087/+0.167
  signed move (DIRECTION)  walk-forward OOS R2 -0.0005   folds -0.001/-0.001/-0.000/-0.000
  corr(trailing range,|move|)  Pearson +0.431  Spearman +0.371  drop top5% +0.319
```
No fold carries it; research/44-volatility-microstructure.md's independently derived +0.119 agrees. **Holds.**

## 84.3 research/00-executive-summary.md is stale on two of its five headline claims

The executive summary is what a reader takes away, and it was written before
H5 and before the account changed.

**Claim 2 — "order flow ... predicts [returns] weakly for seconds to a few
minutes".** That is the *literature's* claim. This project then measured it
(research/51-h5-decided.md) and did not replicate it: fade t = +1.01 at 30s and +0.60 at 60s
against a required 3.0, and `|OFI20|` adds **incremental OOS R2 -0.005** to
magnitude. Contemporaneous explanatory power replicated (that part is right);
forward predictive power did not. **The summary should say the project tested
this and failed to reproduce it.**

**Claim 3 — "the binding constraint is the trailing drawdown, not the profit
target".** True for the $50K trailing account it was written for. The account
actually purchased is a **$25K Static**: the floor is fixed at $<REDACTED> and
never trails, and research/14-static-25k-recalibration.md s14.2 says in its own heading that the binding
constraint is **the clock, not the drawdown**. research/14-static-25k-recalibration.md supersedes research/00-executive-summary.md
and research/00-executive-summary.md was never updated to point at it.

Neither error changes a trading decision today — the accounts they describe
are gone — but both would mislead anyone reading the summary first, which is
what a summary is for.

## 84.4 What I could not audit

Claims 4 and 5 rest on external sources (published pass rates, Topstep's LFA
automation policy). They cannot be checked from here and the LFA question is
still the open item recorded in project memory. Nothing in this session moved it.

## 84.5 Verdict

Two load-bearing positive claims re-verified under stricter tests than they
were originally published with. One fragile statistic found and judged
harmless with a reason. Two staleness errors in the summary, both from notes
being superseded without the summary being updated.

The failure mode of this corpus is **not** fabricated numbers — the numbers
check out. It is **notes that were true when written and were never revisited
after the thing they described changed.** That is a different discipline from
the provenance rule in research/78-the-visual-guide.md, and it needs a different fix: when a note
supersedes an earlier claim, the earlier note gets an explicit pointer.
