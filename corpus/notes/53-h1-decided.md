# 53. H1 DECIDED — PASS, with a caveat that limits what it means

2026-09-07. First hypothesis in this project to clear its pre-registered
decision rule.

## 53.1 The verdict

H1 (research/34-crypto-branch-scoping.md §34.11): *pools whose name contains a bidi-control or zero-width
character collapse to <2% of peak liquidity at a higher rate than pools
without.* Rule: Fisher exact one-sided, **p < 0.01 AND n >= 25 spoofed
pools**, on pools first observed AFTER 2026-08-30T15:30Z.

```
                collapsed  survived
spoofed              25          6      80.6%
clean             1,636      3,858      29.8%

Fisher exact one-sided  p < 0.0001     threshold p < 0.01
n spoofed eligible = 31                threshold n >= 25
```

**PASS.** Applied exactly as written, on data the rule was registered before.
The discovery sample (four pools seen on 2026-08-30) is excluded.

## 53.2 The confound is ruled out

The obvious objection is that spoofed pools are simply smaller, and small
pools rug more. They are not:

```
median peak liquidity   spoofed $4,890   clean $3,564
median observations     spoofed 2        clean 2
```

Spoofed pools are **larger**. Stratifying by peak-liquidity quintile of the
clean distribution and computing the expected collapse count at same-size
clean rates:

```
collapsed: 25    expected: 12.5    excess 2.0x
```

The effect survives.

## 53.3 What limits it — read this before using it

**The effect is not uniform across size, and half the sample sits where it is
weakest.**

```
 quintile  spoof n  spoof rug%   clean n  clean rug%
        1        4     100.0%      1,098      21.0%
        2        9      88.9%      1,099       8.0%
        3        2     100.0%      1,099       6.9%
        4        1       0.0%      1,099      44.0%
        5       15      73.3%      1,099      68.9%
```

**15 of the 31 spoofed pools are in quintile 5, where spoofed 73.3% vs clean
68.9% is nearly nothing.** The strong cells are quintiles 1-3 with n of 4, 9
and 2. The aggregate 2.0x is real but rests on small strata.

**And the clean baseline is non-monotonic in size** — 21%, 8%, 7%, 44%, 69%.
That is unexplained and it matters: if the largest clean pools collapse 69% of
the time, the "collapse" definition is probably catching something other than
rug pulls up there (large pools may simply be volatile enough to lose 98% of
peak liquidity transiently). Until that is understood, the quintile-5 numbers
should not be trusted in either column.

## 53.4 What it is actually good for

This is a **risk filter, not an edge** — exactly as pre-registered. It says
which pools to avoid, and given research/34-crypto-branch-scoping.md §34.1's cost wall (a $1,000 trade in
a $5,000 pool needs a 57.65% move to break even), avoidance is the only
useful thing in that market anyway.

It is also cheap and deterministic: a substring check against a fixed set of
Unicode code points. No model, no fitting, no parameters. That combination is
rare enough to be worth having even at 2x rather than 10x.

## 53.5 Next

- **Explain the non-monotonic clean baseline** before relying on quintile 5.
  Likely the collapse definition needs a floor on observation count or a
  minimum time-to-collapse.
- **Keep collecting.** n=31 spoofed passed the bar but a stratified analysis
  wants more; the collector runs every 15 minutes at no cost.
- Registry updated: H1 stage = DECIDED (PASS).

## 53.6 Honest framing

One pass out of nine registered hypotheses, in the branch that was explicitly
scoped as *not tradeable* (research/34-crypto-branch-scoping.md §34.6: observation only, no capital). It
does not change the trading picture at all. What it does show is that the
apparatus can return a positive verdict when one is warranted — which,
after ~13,600 trials of nothing, was worth establishing.
