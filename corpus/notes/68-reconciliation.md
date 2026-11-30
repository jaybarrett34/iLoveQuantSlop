# 68. Reconciling the ruin figures — and the size lever, restated

2026-09-08 ~02:00 CT. Tonight produced ruin figures of **3.8%** (research/58-brackets-resolved.md) and
**30-43%** (research/67-vpin.md) for the *same* $120/$240 bracket on the *same* explore
data. Read side by side those look like a contradiction. They are not, and the
reconciliation is the most practically important number in the project.

```
research/58-brackets-resolved.md path   1 contract, 3 trades/day, mean hold 106 bars      3.8%
research/67-vpin.md path   same trades, 1 contract                           3.3%
research/67-vpin.md path   same trades, 2 contracts   <- what §67 reported   30.3%
```

The 3.8% and 3.3% agree — same construction, different RNG streams, within
seed noise. **The entire gap is contract size.**

## 68.1 One lot to two lots is 9x

```
1 contract    3.3% ruin
2 contracts  30.3% ruin        9.2x
```

research/54-not-losing.md §54.4 measured this at 19x on 5-minute unbracketed 60-minute holds
and called size "the most violent single lever". On 1-minute data with the
measured-optimal bracket it is **9x** — smaller, because the bracket caps each
trade's damage, and still larger than every other effect measured all night
put together:

```
size 1 -> 2 contracts                        +27.0pp
flat -> 1/ATR sizing                          -5.0pp   (research/67-vpin.md §67.7)
trailing stop instead of fixed                +1.5pp   (research/66-trade-management.md §66.2)
binding daily stop                            -1.4pp   (research/66-trade-management.md §66.5)
VPIN added to the sizing model                +2.7pp   (research/67-vpin.md §67.2)
ATR window, 5 min vs 240 min                  +0.9pp   (research/67-vpin.md §67.7)
```

**Every technique tested tonight is worth between 1 and 5 percentage points.
The second contract is worth 27.** Nothing in the retail corpus, the arXiv
queue, or the machine-learning work comes close to mattering as much as the
single decision of how many lots to press.

## 68.2 A sampling artifact worth flagging

The ATR-window test in §67.7 reported 6 trades/day where every other test on
the same bracket reports 3. Cause: that script started sampling at bar 240 to
accommodate the longest ATR window, so its trades begin later in the session
and are truncated by the close more often, shortening the mean hold and
inflating the implied frequency. Every row in that table shares the bias, so
the comparison BETWEEN windows is valid; the absolute level is not comparable
to the other tables. Recorded so the numbers are not cross-read.

## 68.3 Rule for reading tonight's notes

Ruin figures are only comparable within a table. Three things must match
before two numbers can be set side by side: **contract count, trades per day,
and bracket geometry.** Tonight's tables vary all three, deliberately, and
several of them differ by an order of magnitude for that reason alone.
