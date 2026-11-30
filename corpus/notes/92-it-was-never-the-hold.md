# 92. It was never the hold time — and 'it was the size' was also wrong

2026-09-09. The user: "sometimes, and my biggest losses reflect, that holding
too long is what kills me." That is a testable claim about their own fills.
Reconstructed all 536 round turns across the four accounts by pairing entry
fills to closing fills (FIFO), with the exact per-fill cost
(`fees` + `commissions`, research/88-the-cost-was-too-high.md §88.7).

## 92.1 Break-even, first, because it is one number

At the measured $1.38 round turn and $0.50/tick on MNQ:

    break-even = 1.38 / 0.50 = 2.76 ticks  ~= 3 ticks, 1 lot

Under the old $3.22 assumption it was 6.4 ticks. If you are underwater and
waiting for a rebound, the target is entry **+2.76 ticks** — the cost is
already sunk at the fill, so it does not grow while you wait.

## 92.2 The claim is false, and the truth is worse

**Hold time, with size held constant at 1 lot:**

| hold | n | mean net | total |
|---|---:|---:|---:|
| < 10s | 139 | -1.82 | -253.08 |
| 10-30s | 107 | -2.63 | -281.04 |
| 30-60s | 59 | -0.80 | -46.98 |
| 1-3 min | 37 | -2.94 | -108.64 |
| 3-10 min | 20 | -0.32 | -6.40 |
| 10-30 min | 14 | -10.40 | -145.58 |
| > 30 min | 7 | +89.71 | +627.96 |

**Spearman(hold, net) at size 1: rho = +0.022, p = 0.671.** No relationship in
either direction. Long holds are not the problem, and the one positive bucket
is n = 7 — too small to act on, and the same seven trades research/83-holding-time.md already
flagged. Do not read this as "hold longer."

**Size:**

| size | n | mean net | total | median hold |
|---|---:|---:|---:|---:|
| 1 | 383 | -0.56 | **-213.76** | 16s |
| 2-5 | 112 | -7.19 | -804.98 | 20s |
| 6-20 | 11 | -81.64 | -898.00 | 15s |
| 21-50 | 30 | -97.00 | **-2,910.10** | **9s** |

**41 trades at size >= 10 — 7.6% of all trades — are $3,808 of a $4,827 total
loss. 79%.** Their median hold is 9-15 seconds. They are the FASTEST trades in
the book, not the slowest.

The ten worst trades sum to **-$6,043.80** against a total of **-$4,826.84**:
every other trade in the corpus, combined, is **+$1,216.96**. Their sizes are
50, 50, 50, 40, 50, 50, 15, 50, 10, 50. Their median hold is 13 seconds. The
single worst was **50 lots for 5 seconds, -$3,186.00**.

At 1 lot the account loses **$0.56 a trade** — which is the fee and nothing
else, exactly as research/88-the-cost-was-too-high.md §88.7 found for gross.

## 92.3 CORRECTION — the user pushed back, and was right

"Statistically my biggest loss is going to be my biggest contract size in the
smallest time." Correct, and 92.2's framing was close to tautological. Dividing
P&L by contracts:

| size | n | net PER CONTRACT |
|---|---:|---:|
| 1 | 383 | -$0.56 |
| 2-5 | 112 | -$2.26 |
| 6-20 | 11 | -$6.54 |
| 21-50 | 30 | -$2.15 |

**Spearman(size, net-per-contract) rho = +0.028, p = 0.51.** Size did not make
the trades worse. It made them bigger. And hold time, normalised per contract
with the worst 5% dropped: **rho = -0.022, p = 0.615** — still nothing.

So neither hold time nor size degrades a trade. The size effect in 92.2 is
multiplication, not causation. What size actually does is 92.5.

## 92.4 "Down 4 ticks — hold or cut?" It is a coin, and proving it took two tries

**1-minute bars cannot answer this.** With barriers 1-10 points wide and bar
ranges often larger, nearly every bar spans both, so the tie-break decides
everything: tie->stop gives P(recover) = 0.161, tie->recover gives 1.000, and
the driftless value sits inside that bracket at every level. Uninformative.

Re-run on **138,901 one-second book mids** (depth_load, frozen rows dropped),
the first pass showed P(recover) sitting 0.09-0.18 BELOW driftless everywhere —
an apparently huge continuation effect with se 0.005.

**It was overshoot.** Conditioning on the first *observed* touch of -4 ticks
does not put you at -4: mean actual depth at first observation is **-6.76
ticks**. The benchmark is (N-6.76)/N, not (N-4)/N. Corrected:

| give up | P(recover) | naive | overshoot-adj | diff |
|---|---:|---:|---:|---:|
| -16t | 0.588 | 0.750 | 0.578 | +0.010 |
| -20t | 0.652 | 0.800 | 0.662 | -0.010 |
| -30t | 0.757 | 0.867 | 0.775 | -0.018 |
| -40t | 0.811 | 0.900 | 0.831 | -0.020 |

Zero. Stable across strides of 30/120/600/1800s, so path overlap is not
driving it. **From a small adverse move the market is a coin.** "I'll recover a
few ticks" is neither a good nor a bad instinct; it is worth exactly its
geometry. "50:50 whether it breaks back past my exit" is literally true.

## 92.5 What size ACTUALLY does: it hands your exit to the DLL

The user: "the big losers on 40c might have won if DLL didn't shove me out."
Correct, and it is the mechanism 92.2 missed.

A Daily Loss Limit is a dollar amount, so its distance IN TICKS is inversely
proportional to size. MNQ at $0.50/tick against a $500 DLL:

| size | DLL binds at | P(recover to entry from -6.76t) |
|---|---:|---:|
| 1 | 1,000 ticks | 0.993 |
| 10 | 100 ticks | 0.932 |
| 20 | 50 ticks | 0.865 |
| 40 | 25 ticks | 0.730 |
| 50 | **20 ticks** | **0.662** |

**At 50 lots the DLL is a 20-tick stop you never chose — 5 points, against a
measured 1-minute sigma of 6.03 points.** It fires inside less than one minute
of ordinary noise. At 1 lot it sits 1,000 ticks away and is invisible.

So size does not degrade the trade; it transfers the exit decision from you to
the rule, at a distance that shrinks linearly with lots. The user's felt
experience — "I would have won if it hadn't closed me" — is the correct reading
of their own fills.

Honest limit: at zero edge this does not change EXPECTATION (research/87-geometry-is-frequency.md again).
A tight forced stop trades rare large losses for frequent small ones. What it
genuinely costs is optionality — and, because the DLL locks the session, the
rest of the day as well.

## 92.6 Why the original misdiagnosis is predictable

A 50-lot loss is *memorable*, and it is also usually the trade you sat and
watched. The felt experience is "I held it too long." The measurement is that
it was 50 lots for nine seconds. Duration is salient; size is not, because
size is decided once, before anything happens, and never feels like an action.

This is chart 4 again — 1 -> 2 contracts multiplied ruin by 8.2 — arriving as
a personal number instead of a simulation. It is the only lever in this project
with a measured sign, and it is the one the user's own fills identify as the
entire loss.

Fair note: the 50-lot trades were a deliberate experiment (the "intrasecond
swings at 30-50 contracts" run), not carelessness. The experiment returned a
clear answer.
