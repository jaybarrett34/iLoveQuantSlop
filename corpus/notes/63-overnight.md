# 63. The overnight session, finally measured

2026-09-08 ~03:30 CT. research/51-h5-decided.md §51.1 recorded a gap and never filled it:

> RTH fraction: 97.5% of raw rows. **Zero overnight coverage — nothing here
> generalizes to ETH.**

Every result in this project — 620 configs, the GBM, the bracket table, the
magnitude model — is RTH-only. `data/mnq_history_full.json` has contained the
overnight session all along; it went unused because everything was built on
the 5-minute RTH series.

## 63.1 The measurement

1-minute bars, 2021-2025, 60-minute forward moves, one contract per day so no
roll is crossed. Segments in CT: RTH 08:30-15:00, ETH-eu 02:00-08:30 (Europe),
ETH-eve 17:00-02:00 (US evening into Asia).

```
  segment         n   med |move|      p90   med vol/min   cost/move
      RTH    32,699   $      62   $   198         2,201       5.2%
   ETH-eu    33,556   $      36   $   128           409       8.9%
  ETH-eve    46,379   $      22   $    72           183      15.0%
```

**The move shrinks and the cost does not.** ETH-eve carries 0.35x the RTH move
on 0.08x the volume; ETH-eu is 0.59x the move on 0.19x the volume. Since
$3.22 is a fixed dollar amount, the only number that matters here is the last
column: **cost is 1.7x to 2.9x more binding overnight.**

## 63.2 Why that settles it without a single strategy test

The project's entire finding is that gross edges are smaller than costs. The
best result ever recorded was 30% of the cost it had to beat (research/54-not-losing.md §54.1).
Overnight, the same fixed cost eats **15% of the median move** against 5.2% in
RTH. Any edge would have to be roughly three times larger to clear the same
bar, in a session that is thinner and therefore slips worse than the 4 ticks
the cost model assumes.

**No overnight strategy sweep was run, and none should be.** Adding 620
configurations to the trial ledger to search a regime where the binding
constraint is three times tighter is spending trials to confirm arithmetic.
This is recorded as a boundary, not a hypothesis.

## 63.3 It also validates last night's execution call

The one-shot was armed for the 09:35 ET open rather than fired into the
overnight book at 23:51 CT, on the grounds that 96.8% of stop-outs from an
overnight entry would land in a book 2-4 contracts deep. The barrier
arithmetic had favoured firing immediately by +1.09pp.

This is the independent confirmation: **ETH-eve volume is 8% of RTH** across
five years, not just on the night it was sampled. The thin book was not a
Labor Day artifact.

## 63.4 The honest limit

This measures the *regime*, not a strategy in it. It says the cost/move ratio
is far worse overnight and that the conclusion follows from arithmetic. It
does not prove no overnight edge exists — only that one would need to be
about three times larger to be worth the same, and that nothing in five years
of this project suggests edges of that size exist anywhere.
