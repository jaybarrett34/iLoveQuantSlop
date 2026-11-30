# 69. P(green | where the trade actually is)

2026-09-08 ~02:15 CT. The entry probability for the one-shot is 13.4-14.7%
(research/57-the-one-shot.md). Once it is live that number is stale — what matters is the
probability from the current state. Built `shot_conditional.py` so the morning
analysis queries a precomputed answer instead of improvising one.

## 69.1 A sparse first attempt

One entry per session (09:35, matching the order) gave at most 998 paths.
Conditioning on both "still alive" and "unrealised P&L near x" left almost
every cell under 25 analogues and the table printed as dashes.

Fixed by using **every** entry point in each session, strided 10 minutes. The
conditional depends on the STATE — minutes remaining and current excursion —
not on the wall-clock time the trade opened, so all entries are valid
analogues. Each path carries its own remaining length, so the forced-flat case
stays correct per path.

## 69.2 The table

5 lots, target +$852, stop -$130, explore 1-minute paths:

```
 elapsed     -$100     -$50       $0    +$100    +$250    +$500
at entry        3%       8%      10%      23%      43%        -
 +25 min        5%       5%       6%      11%      27%      48%
   +1 hr        0%       2%       5%       8%      20%      42%
   +2 hr         -       1%       5%       5%      14%      37%
   +4 hr         -        -        -       5%       5%      23%
```

('-' is fewer than 25 analogues, not a zero.)

## 69.3 What it says

**The trade is largely decided in the first hour.** At flat P&L the
probability falls 10% -> 6% -> 5% within sixty minutes, because the clock to
cover +$852 is the binding resource and it only shrinks. Time is not neutral
here; it is a one-way cost.

**Being anywhere but well ahead means roughly 5%.** Every cell at or below
$0 P&L, at any elapsed time past entry, sits between 0% and 6%. There is no
state in which "flat but still alive" is encouraging.

**It only becomes a real bet above +$250**, where entry-time probability is
43% and even four hours in it is meaningful at +$500.

So the honest morning read, if the position is open and flat: it is not a
14% bet any more, it is a 5% bet, and it stopped being the former within an
hour of the open.

## 69.4 Usage

```
./.venv/bin/python shot_conditional.py                       # the table
./.venv/bin/python shot_conditional.py --pnl -60 --et 10:30  # one state
```

Reports n for every query and refuses to give a number below 25 analogues
rather than extrapolating.

## 69.5 Consistency check against research/57-the-one-shot.md — and a flaw in this tool

The table's "at entry, $0" cell reads 10%, where research/57-the-one-shot.md reports 13.4-14.7%.
Checked rather than assumed, because tonight has produced two numbers that
looked contradictory and were not, and one that looked fine and was wrong.

Same path construction, unconditional:

```
entry 09:35 only (the actual order)   n=   998   green 14.63%  stop 84.57%  flat 0.80%
all entries strided 10 min (pooled)   n=32,934   green 10.48%  stop 81.99%  flat 7.53%
research/57-the-one-shot.md reported                                green 13.4-14.7%           flat 0.3-1.7%
```

**The 09:35 figure reproduces exactly: 14.63%, against research/57-the-one-shot.md's 14.7%.** The
entry estimate for the live order is confirmed on a third independent
construction.

The gap is entirely the pooling, and the mechanism is visible in the flat
column: later entries have less clock, so 7.53% of pooled paths reach the bell
unresolved against 0.80% of 09:35 entries. Same reason P(green) is lower.

### The flaw

**This means the table's baseline is not the trade's baseline.** Its "at
entry" row is a pooled 10.5%, while the order it exists to advise on starts at
14.6%. Every cell is internally consistent, and the levels are anchored 4pp
low relative to the actual position.

Fixed by labelling rather than by rebuilding: restricting the conditional to
09:35 entries would restore the anchor and return the table to the sparse
dashes of §69.1, which is worse. **The table should be read as a SHAPE — how
probability decays with elapsed time and rises with P&L — anchored on 14.6%.**
The tool now prints that caveat under every run.

The qualitative conclusions in §69.3 are unaffected: the decay with time, the
flatness of everything at or below $0, and the threshold near +$250 are all
relative statements within the table.
