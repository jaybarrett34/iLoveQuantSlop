# 107 — Scoring the read against a coin

## The distinction that makes this measurable

Twelve entry tests in this project are null. That result is often stated as
"direction is not predictable", which is sloppy and was pushed back on
correctly: the defensible claim is *not predictable from the features tried,
at the horizons tried, net of cost*. It is an upper bound on a feature set.

"Will price go up" is not answerable. "Is this person's stated read better
than chance" is, because it is a measurement rather than a forecast. It has
the same shape as the capture result (§103.63) — the one measurement in this
project that separated from its null: 64.3%, 95% CI [46.4, 82.2], t=3.45,
p=0.0073 against a 37% mechanical benchmark.

## Design

`tools/reads.py`. Four constraints, all of which exist to stop the result
being unfalsifiable after the fact:

1. **Logged before resolution.** The call is written with the price at the
   moment it is made. Nothing is scored that was not recorded first.
2. **Horizon fixed at call time.** A call without a horizon cannot be wrong,
   so the scorer refuses it rather than guessing one.
3. **A paired coin on the same tick.** The coin runs the same gauntlet on the
   same tape. Without it a hit rate is uninterpretable — 54% looks like skill
   until something random posts 54% beside it.
4. **Scored net of cost.** 2.77 ticks per round turn is subtracted. A 51% hit
   rate that pays the fee schedule is a losing read, and reporting hit rate
   alone hides that.

Three sources are logged: `user`, `claude`, `coin`. The `claude` arm is a
control on whether *having a read at all* is worth anything; the expectation
is that it sits on the coin, and saying so in advance is what makes the
comparison honest.

## Reading the output

Wilson intervals, because n is small and a normal interval misbehaves near
the edges. The coin row is the null. A read is interesting only if its
interval clears the coin's — and the expected outcome, stated here before the
data exists, is that it does not.

## Power

At 8 calls/hour the interval on a hit rate is still ±11pp at n=80. Nothing
should be concluded from the first day. The prior account's failure showed up
as a *drift* — first 14 round turns +$3.90/lot at 78s median hold, last 14
−$2.80/lot at 23s — so the series matters more than the pooled number, and
the series needs weeks.

## Status

Instrument built, null pre-registered, no data yet.
