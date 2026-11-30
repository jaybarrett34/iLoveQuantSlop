# 88. The cost constant is roughly twice what it should be

2026-09-08 ~21:55 CT, working unattended. Found while checking why a 32-tick
stop cost $20.22 when it should have cost $17.22.

## 88.1 What the project assumes, and what actually filled

```
  bracket_1m.COST = FEES_RT["MNQ"] + 4 * TICK_VALUE["MNQ"]
                  = $1.22 + $2.00 = $3.22
```

Measured on 19 live bracketed round turns placed by `auto_run.py` tonight, with
the book snapshotted at decision time:

```
  EXIT slippage (bracket fill vs the barrier price)
    on STOPS    n=12   mean +0.9 ticks   (11 of 12 were 0 or 1 tick; one 6-tick outlier)
    on TARGETS  n= 7   mean  0.0 ticks
    all         n=19   mean +0.6 ticks

  ENTRY slippage (market fill vs the far side of the quote)
    n=16   mean -0.19 ticks   median 0.0
```

```
  fees + commissions               $1.22
  entry slippage  0.0 ticks        $0.00
  exit  slippage  0.6 ticks        $0.30
  --------------------------------------
  MEASURED round turn              $1.52
  project assumption               $3.22
```

## 88.2 Why the assumption was wrong

Four ticks is what a **market-in / market-out** round trip costs: cross the
spread twice, plus impact. But a **bracketed** trade does not exit at market.
It exits at a *limit* (the target, which fills at the limit price or not at
all — zero slippage by construction) or at a *stop* (which slips about one
tick on a liquid book). Only the entry crosses the spread, and on MNQ with a
1-2 tick spread and 3-10 lots resting, a 1-lot market order fills at the quote.

The constant modelled the wrong order type for every bracketed backtest in
this project.

## 88.3 What changes

```
  stop/targ    mean @ $3.22   mean @ $1.52   ruin @3.22   ruin @1.52
  $ 40/$80          -3.511         -1.811        18.2%         7.9%
  $ 60/$120         -3.172         -1.472         7.3%         4.0%
  $120/$240         -2.290         -0.590         4.0%         3.0%
```

**Ruin figures roughly halve at tighter brackets.** Every number I have given
the user for bracket ruin has been pessimistic by up to 2x.

**No conclusion reverses.** The nulls were all killed by t-statistics, not by
the cost line: H5's gross edge was $0.29 against a $3.22 cost and is still
$0.29 against $1.52; the 15m breakout still fails out of sample; "follow the
gap" still has t=+0.77. The cost correction moves magnitudes, not verdicts.

The size lever is **unchanged in direction and slightly stronger**: 1->2
contracts goes from x8.2 to **x9.3**, because the 1-contract baseline falls
further than the 2-contract one.

## 88.4 Not changed in code yet, and why

`n = 19 exits / 16 entries, from ONE overnight session.` That is not enough to
rewrite a constant that every backtest in the project depends on. Two specific
reasons to be careful:

- The overnight book is thinner (research/63-overnight.md: 2-4 contracts deep), so RTH
  slippage should be **no worse** — the direction of the bias is favourable,
  but that is an argument, not a measurement.
- All 19 were 1 lot. Slippage is size-dependent and the user has traded 15.

**Action: keep COST at $3.22, treat every published ruin figure as an upper
bound, and replicate across RTH before changing it.** `auto_run.py` now
records the book at entry on every trade, so the sample builds itself.

## 88.5 The pattern this makes

Third time today the same shape: a constant that everything depends on,
never checked against reality.

- research/78-the-visual-guide.md s78.6: `FEES_RT = 1.22` never divided against real fees — it was
  right, exactly.
- research/87-geometry-is-frequency.md: `bracket_1m.ruin` derived trades-per-day from hold length, so the
  ratio finding was a frequency finding.
- here: 4 ticks of slippage assumed for an order type the strategy never uses.

None of these needed new data. All three needed somebody to divide.

---

## 88.5 The fee half is now confirmed on 330 trades — the slippage half is not

2026-09-09 ~00:20 CT, building `account_report.py` for the 1.5K account.

`/api/Trade/search` reports `fees` of **exactly $0.36 per contract** on all 330
closed trades. But the account's balance is **$0.86/contract lower** than that
endpoint's own `profitAndLoss - fees` implies. Reconstructing the equity curve
from the reported numbers lands $284 above the real balance.

    reported   $0.3600 / contract
    unreported $0.8600 / contract   <- balance minus the endpoint's accounting
    total      $1.2200 / contract

`harness.costs.FEES_RT["MNQ"]` is **$1.22**. The residual reproduces it exactly.

**Read this carefully — it is one equation.** The residual is solved for under
the assumption that the account started at $0, so start balance and unreported
fee are not separately identified. What makes the agreement meaningful is that
$1.22 was established *independently* (notes: $478.24 over 784 contracts).
Two unrelated derivations landing on the same constant is a real check; it is
not a second measurement.

**What this does NOT touch.** `bracket_1m.COST = FEES_RT + 4 ticks = $3.22`.
This confirms the $1.22 term and says nothing about the $2.00 slippage term.
research/88-the-cost-was-too-high.md's headline $1.52 round-turn implies slippage of about $0.30 — roughly
0.6 ticks, not 4. **That remains 19 fills from one overnight session and the
RTH replication is still outstanding.** `COST` stays at $3.22.

## 88.6 The decomposition that follows from it

With the reconciled cost, the 1.5K account's 330 trades:

| | |
|---|---|
| net / trade | **-$1.408** |
| gross, before cost | **-$0.188**  (t = **-0.23**) |
| cost / trade | **-$1.220** |

**The fee is 87% of the average loss, and the gross is statistically zero.**
The account did not lose money by being wrong about direction. It lost money by
paying $1.22 a go to find out it was a coin — 330 times, which is $402.60 of
fee against a $500 floor.

---

## 88.7 CORRECTION to 88.5 — there was never an unreported fee

2026-09-09. §88.5 claimed `/api/Trade/search` under-reports cost by
$0.86/contract, "a fee the endpoint never surfaces." **That is wrong.** The
endpoint returns TWO cost fields and I summed only one:

    fees        $0.36 per fill
    commissions $0.25 per fill      <- never summed
    total       $0.61 per FILL

and I divided by *closed trades* (331) rather than *fills* (662). A round turn
is two fills: **2 x $0.61 = $1.2200**. Re-running with both fields on all 662
fills of account 90000002:

| | |
|---|---|
| gross P&L | -$97.50 |
| fees + commissions | $403.82 |
| net | **-$501.32** |
| balance | **-$501.32** |
| implied start | **$0.00, exactly** |

Zero residual. Nothing is hidden. The *conclusion* of §88.5 survives — the
round turn is $1.22 and `FEES_RT` is right — but the mechanism I described was
an artefact of my own arithmetic, and it was stated confidently. The
decomposition also shifts: gross is **-$0.295/trade** over 331 round turns, not
-$0.188, and the fee is **80%** of the average loss, not 87%.

## 88.8 The slippage half, measured at last — and the wait was unnecessary

The RTH replication has been "outstanding" for days for want of RTH fills. It
never needed them. Slippage needs fills **timestamped against the book**, and
the depth recorder has bid/ask at ~1s resolution since 2026-09-01.
`slippage_book.py` matches every fill to the nearest snapshot within 2s:

    BUY  pays the ASK -> slip = fill - ask
    SELL pays the BID -> slip = bid - fill

**311 matched fills** (5 trimmed at |slip| > 10 ticks):

| | trimmed mean | se | median |
|---|---|---|---|
| all fills | **+0.16 t** | 0.13 | 0.00 |
| RTH | +0.13 | 0.18 | 0.00 |
| overnight | +0.22 | 0.19 | 0.00 |

Slippage is **+0.33 ticks per round turn = $0.16**, and at t = 1.2 it is not
distinguishable from zero. So:

    measured round turn  = $1.22 fee + $0.16 slippage = $1.38
    bracket_1m.COST      = $1.22 fee + 4 ticks $2.00  = $3.22   OVERSTATED 57%

This lands on research/88-the-cost-was-too-high.md's original $1.52 from 19 fills, by a completely
different instrument. Two independent methods agree; the 4-tick assumption is
wrong by an order of magnitude, not a little.

`bracket_1m.COST` is still $3.22 in code. Changing it is a real edit — ~50
notes were computed against it — so it is being reported, not silently
switched. Direction of the effect is already on record: it halves every ruin
figure and flips no verdict.

## 88.9 The instrument defect that nearly produced a fabricated result

The FIRST run of `slippage_book.py` reported buy slippage of **+25.99 ticks**
and sell slippage of **-27.54**. Enormous, symmetric, and both medians 0.00 —
the signature of a minority of fills matched against a badly wrong book.

Cause: **`ts` in a depth snapshot is the WRITE time, not the quote time.** When
the feed dies the recorder keeps writing rows with fresh timestamps carrying
the last known book. A "how old is this row" check cannot see it — the row is
0.2 seconds old and the price in it is four hours stale. Every outlier was on
2026-09-03 against a frozen 29,492.00/29,492.25 quote, compared to fills 90
points away.

Measured across 164,446 snapshots, runs of an IDENTICAL (bid, ask):

    12,364 / 9,633 / 7,258 / 96 / 14 / 12 ...

**Nothing lies between 96 and 7,258.** The distribution is bimodal, so the
cutoff is not a judgement call. 29,255 rows — **17.8% of the corpus** — are
dead feed. This is the same failure that fed 4.5-hour-old book state to
`auto_run` on 2026-09-08; the fix then was a staleness check on the timestamp,
which by construction cannot catch this.

All depth reads now go through `depth_load.py`, which drops frozen runs. Both
analyses were re-run against it. `book_regime.py`'s conclusion survived
unchanged (mean-spread ratio 1.31x -> 1.27x); `slippage_book.py`'s did not
exist until the filter was applied.
