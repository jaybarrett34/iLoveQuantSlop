# 91. A cheaper cost is not a discovery — and the other instruments already answered

2026-09-09. Two questions: is there any way to get slightly better than 50/50
on direction, and has any of this been tried outside MNQ. Both have answers
already in the corpus, and the new cost constant (research/88-the-cost-was-too-high.md §88.8) changes one
of them in a way that is a trap rather than an opening.

## 91.1 The other instruments answered this a while ago

`results/cross_instrument.json` — the frozen rule (vol > 1.5x trailing-12,
follow the bar body, hold 12 bars), 180 days live, each instrument priced with
its own tick value:

| | n | mean $/trade | t | win |
|---|---:|---:|---:|---:|
| MNQ | 63 | **+29.20** | +1.79 | 55.6% |
| MES | 145 | -3.31 | -0.53 | 53.1% |
| MYM | 148 | -2.48 | -0.55 | 54.1% |
| M2K | 198 | -3.00 | -1.25 | 46.0% |

Positive on one instrument, negative on the other three, **and MNQ has the
SMALLEST sample of the four.** That is the textbook overfit signature and it is
the single cleanest piece of evidence in this project that the MNQ result was
noise. research/36-volume-decomposed-and-the-news-filter.md §36.1 killed the previous candidate the same way — not with
more data, but with more instruments.

Note that `cross_instrument.py` charges **fee only ($1.22), no slippage**. It
was already more generous than the newly measured $1.38, so the cost
correction cannot rescue it. If anything those means get slightly worse.

## 91.2 Re-pricing the FVG sweep: 10 -> 28 profitable cells, 0 real ones

The FVG cross-instrument sweep DID use the 4-tick assumption, and it charged
**MES $6.22** against MNQ's $3.22 purely because MES has a $1.25 tick. That is
a real mispricing: at the measured 0.33 ticks/round turn, MES costs **$1.63**.

Re-priced, all 60 cells:

| | old cost | measured cost |
|---|---:|---:|
| cells with net/trade > 0 | **10 / 60** | **28 / 60** |
| best cell (MNQ\|20\|60) | +$10.51 | **+$12.34** |
| MES\|0\|60 | **-$0.55** | **+$4.04** |

MES|0|60 flips sign, exactly as the mispricing predicted.

**And not one cell became real.** Max `t_gross` across all 60 is **2.57**,
against a noise ceiling of **3.094** for this sweep alone and **4.044** once
prior trial spend is counted.

## 91.3 The rule this establishes

**Cost changes PROFITABILITY. It cannot change SIGNIFICANCE.** `t_gross` is
computed before costs and is untouched by any cost constant. A cheaper fee
moves the net-P&L column and leaves the evidence column exactly where it was.

That makes the correction in research/88-the-cost-was-too-high.md a **new p-hacking hazard**, not an
opening. Before it, 10 of 60 cells looked profitable and it was easy to
dismiss them. After it, 28 of 60 do, and MNQ|20|60 at +$12.34/trade over 1,919
trades looks like a strategy. Its t_gross is 1.70 against a bar of 4.04.

The honest statement of what the cheaper cost bought:
- it made short holds *less bad* — the 10%-of-move boundary moved from 11
  minutes to 2 (research/88-the-cost-was-too-high.md §88.8 + the re-derivation)
- it did **not** produce a single signal that clears its own noise ceiling
- it did make a lot of noise look tradeable, which is worse than it sounds

## 91.4 Direction, once more, with the number

No. The best conditional tilt ever measured here moved a hit rate by roughly 5
points on a sample too small to resolve it (research/80-the-tick-scale-surge.md). The high-capacity model
scores 0.98 AUC in-sample and 0.50 out (chart 3). 1,000 prior-day direction
cells landed at the 43rd percentile of their own null (research/89-yesterday-does-not-pick-a-side.md). Four
instruments disagree with each other (91.1). There is no version of "slightly
better than 50/50" in this corpus that survives its own trial count.
