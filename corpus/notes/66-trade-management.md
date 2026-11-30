# 66. Trade management — the family research/47-the-guru-sweep.md never tested

2026-09-08 ~06:30 CT. research/47-the-guru-sweep.md swept 620 configurations across four families
and all of them were **entry signals**. The retail corpus spends at least as
much time on what to do AFTER entry — move the stop to breakeven, trail it,
scale out at 1R — and none of that was ever tested here. All three claims are
falsifiable.

Same entries, same paths, same $120/$240 geometry, explore only. Any
difference is the management rule alone.

## 66.1 A bug first, because the first answer was impossible

The first run returned **+$17.14/trade at t=+82** for scaling out. A
zero-edge process cannot produce that, so it was a bug and not a finding.
Two lookahead errors, both mine:

- the scale-out was checked **before** the stop, so any bar spanning both got
  the favourable read — while every other rule got stop-first. Inconsistent
  and optimistic.
- the trailing/breakeven stop was raised using the **current** bar's high
  before that same bar's low was tested. You cannot trail to a high that has
  not printed.

Fixed: stop checked first in every mode, trail updated only after the bar is
resolved. Recording it because "+$17/trade at zero edge" is exactly the shape
of a result that gets published instead of debugged.

## 66.2 The corrected result

```
                  rule   mean $   win%    sd  tr/day    ruin
       fixed $120/$240    -2.29  42.9%   126       3    4.0%
       stop->BE at +1R    -2.30  38.3%   119       3    3.2%
    trailing $120 stop    -2.37  39.9%   100       5    5.5%
       half off at +1R    -2.74  49.1%   107       3    1.6%
```

**Expectancy is identical across all four, to within $0.45.** It has to be —
at zero directional edge no exit rule can manufacture one, because none of
them has any information the entry did not. Every mean is the cost and
nothing else.

**What they change is variance and win rate, and those move in opposite
directions from comfort.**

## 66.3 The three things worth taking

**Scaling out is the worst on expectancy and the best on ruin.** It costs
$0.45/trade — the most of any rule — because it halves the winners while the
losers still run the full stop until breakeven engages. And it drops ruin to
**1.6%**, the lowest of the four, by removing the tail. It also raises the win
rate to **49.1%**, the highest. So the rule that feels best is simultaneously
the most expensive and the safest, which is why it is both universally taught
and universally argued about. Both camps are right about different columns.

**Trailing stops are the trap.** Lowest standard deviation of the four ($100
vs $126) and the WORST ruin at 5.5%. The reason is not variance at all — a
trailing stop resolves trades faster, so trade frequency rises from 3/day to
**5/day**, and you pay $3.22 more often. The per-trade risk falls and the
per-day risk rises. This is the same mechanism as research/58-brackets-resolved.md's bracket table,
where tight stops ruin 96.8% of accounts by trading 50 times a session.

**Breakeven stops do almost nothing.** -$0.01 on expectancy, 3.2% vs 4.0%
ruin. The most argued-about rule in the retail corpus is very close to a
no-op.

## 66.4 Why this family loses, in one line

Nothing here is an edge and nothing here destroys one. **Trade management is a
variance and frequency instrument that retail literature sells as an
expectancy instrument.** The canon's error is not that the rules are bad — it
is the category: they are being taught as ways to make money, and they are
ways to choose a distribution shape.

That is a second, distinct answer to "why do popular methods lose", alongside
research/47-the-guru-sweep.md §47.3's "taught to fade something that trends". The first is about
direction. This one is about the belief that exits can add expectancy.

Trials: 4 management rules x (expectancy, ruin) = **8**. Ledger ~13,660.

## 66.5 Daily stop rules — the same lever, pulled the other way

"Stop after N consecutive losses" and "stop at -$X for the day" are as widely
taught as the exit rules above and were equally untested. Unlike exit
management, these change **how many trades you take**, which is the one thing
that has mattered everywhere in this project.

Explore only, $120/$240, 1 lot, 20 days:

```
         daily stop rule  tr/day  median 20d    ruin
      none (trade all 3)    2.98      -$154    3.2%
  stop after 2 consec L      2.67      -$149    1.8%
  stop after 3 consec L      2.98      -$154    3.2%   never binds
       stop at -$150/day     2.77      -$133    2.2%
       stop at -$250/day     2.98      -$154    3.2%   never binds
       stop at -$400/day     2.98      -$154    3.2%   never binds
```

**The binding rules cut ruin 3.2% -> 1.8%, a 44% relative reduction, AND
improve median P&L.** That is the first rule tested tonight that helps both
columns at once, and the mechanism is not subtle: fewer trades means the
$3.22 is paid less often. There is no edge involved and none is needed.

**Half the rules never bind.** With 3 trades a day at a $120 stop the worst
possible day is about -$360, so a -$250 or -$400 daily limit is decorative,
and "3 consecutive losses" is the entire day anyway. A stop rule that cannot
trigger is not conservative, it is inert — and it is the version most often
quoted, because a loose limit feels prudent and costs nothing to follow.

## 66.6 The unifying result across research/58-brackets-resolved.md, 66.2 and 66.5

Every rule tested tonight acts through **trade frequency**, and the sign of
its effect follows the sign of its effect on frequency:

```
                        frequency        ruin
tight brackets           3 -> 50/day    4.5% -> 96.8%   research/58-brackets-resolved.md
trailing stop            3 -> 5/day     4.0% ->  5.5%   s66.2
daily stop (binding)     3 -> 2.7/day   3.2% ->  1.8%   s66.5
scaling out              3 -> 3/day     4.0% ->  1.6%   s66.2 (variance route)
```

At zero directional edge, **expected loss is trade count times cost, and
almost every popular technique is a trade-count instrument wearing an
expectancy costume.** Trailing stops raise the count and are taught as
protective. Daily stops lower it and are taught as discipline. Only the second
group is named honestly.

Trials: 6 stop rules. Ledger ~13,666.
