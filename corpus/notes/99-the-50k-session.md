# 99. The 50K's first two sessions — you were right, and it still lost

2026-09-09 ~21:20 CT. The 50K came back at the session roll and traded. User:
"Risky, but I think I had a general sentiment and understanding of market
direction." Testing that against the fills.

33 round turns from 66 fills, sizes 25 and 40, median hold **7 seconds**.

## 99.1 The headline

| CME session | n | gross | cost | NET | win% |
|---|---:|---:|---:|---:|---:|
| 2026-09-09 (09-08 eve) | 16 | **-$440.00** | $616.10 | **-$1,056.10** | 31% |
| 2026-09-10 (tonight) | 17 | **+$935.00** | $610.00 | **+$325.00** | 41% |
| **total** | 33 | **+$495.00** | **$1,226.10** | **-$731.10** | 36% |

**Tonight was net positive after costs — the first such session in the corpus.**
And across both, **cost is 248% of gross profit.** The direction made $495; the
toll took $1,226.

## 99.2 The sentiment claim, tested

Gross per contract **+$0.591**, sd $5.22, **t = +0.65, p = 0.52** at n = 33.
Not distinguishable from zero — but note the *sign is positive*, which is more
than most things in this project manage.

- to clear t = 2 at n = 33 you would need **+$1.82/contract**; you have +$0.59
- **312 trades** would be needed to resolve an effect of this size

So the honest verdict is **underpowered, not refuted** — the distinction
research/20-optional-stopping-ceiling.md §20.x insisted on. Two sessions cannot settle it either way.

## 99.3 Why a positive gross still lost money

- break-even is **2.76 ticks** (research/88-the-cost-was-too-high.md §88.8)
- **only 12 of 33 trades cleared it** — 36%
- median capture **+1.0 tick**, mean +1.18
- at the median 7-second hold, ordinary noise is **~8.2 ticks**

**A 1-tick edge is being read out of 8 ticks of noise, and 2.76 ticks of it
belongs to the broker before you keep any.** That is the whole loss, and it is
a holding-time problem, not a direction problem — the one lever research/92-it-was-never-the-hold.md said
does not matter *at size 1* becomes decisive at 25-40 lots, because the cost
per round turn scales with size while the tick threshold does not.

## 99.4 research/96-your-fades-are-the-leak.md's fade finding did NOT replicate forward

First out-of-sample look, and it inverted:

| | n | net/contract | win% | median ticks |
|---|---:|---:|---:|---:|
| WITH trend | 16 | **-$1.38** | 31% | -2.0 |
| FADE | 17 | **+$0.07** | 41% | +1.0 |

In-sample it was +$1.49 with-trend vs -$4.01 fade. Forward it is the other way
round. At n = 16/17 this is noise in both directions and settles nothing — but
it is the first forward evidence and **it does not confirm.** research/96-your-fades-are-the-leak.md §96.5
pre-committed to ~100 trades before believing it; 33 is not that, and the sign
flip is exactly why that bar was set.

## 99.5 Two account facts, both corrected

**The $252.50 was my own arithmetic, not missing data.** Yesterday I summed
`fees` ($363.60) and not `commissions` ($252.50) — **research/88-the-cost-was-too-high.md §88.5's error
again**, which I had already found and fixed for the 1.5K in §88.7 and never
back-applied here. With both: -$440.00 gross - $616.10 = -$1,056.10, and
$<REDACTED> - $1,056.10 = **$<REDACTED> exactly**. Start $<REDACTED>, floor
$<REDACTED>, zero residual. The stale caveat had propagated into research/90-the-rules-are-the-object.md §90.8
and every room figure since; it is now removed from `oco.ACCOUNTS`.

**The intraday peak did NOT move the floor.** Equity touched **$<REDACTED>**
intraday tonight. help.topstep.com/8284204: the MLL *"rises as your end-of-day
balance grows"* while *monitoring* is intraday. The 09-09 session closed at
$<REDACTED>, so the ratchet never fired.

**Live consequence:** the floor stays $<REDACTED> **unless a session CLOSES above
$<REDACTED>.** Current balance $<REDACTED> — $731.10 below that line. Closing above
it converts a gain into a permanently higher floor, which is the trailing-MLL
trap that killed 90000003 ($2,052 through a ratcheted floor).

## 99.6 Third independent confirmation of the fee constant

Cost per contract across all 33 round turns: **$1.220**. Against
`FEES_RT["MNQ"] = $1.22`. Exact, on a different account, a different session,
and a different size regime from the 662-fill reconciliation in research/88-the-cost-was-too-high.md §88.7.
