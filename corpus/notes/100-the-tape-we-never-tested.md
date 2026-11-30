# 100. The 72% of the tape we never tested — and what was in it

2026-09-14, a two-hour self-directed session. Asked to go back to the
"guru-esque" material — time intervals, VWAP, GEX, counter-ICT, FVG, session
structure — tie it to a fast algorithmic bot with tiered setups, and shift the
objective from big wins to CONSISTENCY. Four research bots ran in parallel on
video/course scraping, prop-firm practitioner consensus, GEX data availability,
and literature verification.

## 100.1 The finding that reframes research/40-fair-value-gaps.md-47

`short_horizon.bars()` line 171:

```python
b = [x for x in b if time(9, 30) <= x["et"].time() < time(16, 0)]
```

Every one of the 620 guru cells in research/47-the-guru-sweep.md ran inside that filter. So did the
216 ICT cells in research/41-ict-smc-family.md, the 92 classic indicators in research/42-classic-indicators.md, the 105
time-of-day buckets in research/43-time-of-day.md. **All of it was RTH.**

The explore corpus is 1,416,102 one-minute bars over 1,034 CME trade days.
396,465 are RTH. **72% of the tape had never been scored.** And the user's own
50K fills (research/99-the-50k-session.md) are timestamped 19:01 and 22:05 ET — outside the filter.
Every backtest this project has ever run was silent about the session they
actually trade.

Worse for research/41-ict-smc-family.md specifically: ICT's load-bearing claims are about session
structure — the Asian range, the London judas swing, the killzones. Testing
those on RTH bars removes the clock the doctrine is built on. research/41-ict-smc-family.md tested
ICT's bar shapes and called it ICT.

New: `globex_bench.py` (24h, 1-minute, CME trade day, session-tagged,
multi-symbol, vectorised) and `session_lab.py` (387 pre-registered cells).

## 100.2 A null of my own that was vacuous

`family_null()` originally permuted CME trade-day labels, following research/89-yesterday-does-not-pick-a-side.md.
It printed **family-wise p = 1.000 for all five families.** That is not a
result — it is a tell.

Mean and variance are order-invariant. Permuting the day labels of a cell that
trades every day returns the identical t. `null_max == obs` by construction.
research/89-yesterday-does-not-pick-a-side.md's design is correct for cells that fire on SUBSETS of sessions, which
is what that note swept; applied to always-on cells it is empty.

Replaced with a circular rotation of the signal against the tape by a random
number of MINUTES. Same families, re-scored:

| family | cells | p (day-perm, wrong) | p (rotation) |
|---|---:|---:|---:|
| A session drift | 183 | 1.000 | **0.003** |
| B ICT with the clock | 72 | 1.000 | 0.283 |
| C VWAP | 60 | 1.000 | 0.063 |
| D FVG 1m | 48 | 1.000 | 0.043 |
| E macro window | 24 | 1.000 | 0.517 |

## 100.3 The candidate, and how it died

Family A's maximum was the London morning. The tradeable form is one trade per
day — the sweep's "long every bar in the 06:30 bucket" is thirty overlapping
positions and does not exist. `london_drift.py`, one entry per day, no
clustering:

```
enter LONG 03:30 ET, hold 30m    n=1,034  t=+3.64  gross +$4.853/trade
                                 net +$3.468  win 54.2%  4/4 years positive
```

It then passed the tests that have killed everything else here:

| test | result |
|---|---|
| per-year sign | 4/4 positive (research/27-tranche-correction.md's candidate died here) |
| cross-instrument | **4/4** — MNQ +3.64, MES +3.32, M2K +2.82, MYM +2.39 |
| out-of-sample tranche | validate +$2.17/trade, vault +$2.55 — sign held |
| cost | survives to $4.85/RT; dies only past that |
| path | +$3,586 at 1 lot, max DD $569, Sharpe 1.29 |

I was about to treat the cross-instrument result as decisive. **It is not.**
MES/MYM/M2K at 03:30 ET are one common European-open flow, correlated ~0.9 at
a 30-minute horizon. 4/4 rules out an MNQ data artifact; it is close to ONE
independent test, not four.

Then the literature bot returned, and it is the whole story:

- **"The Overnight Drift"**, Boyarchenko, Larsen & Whelan — NY Fed SR 917;
  *RFS* 36(9) 2023, 3502–3547. 02:00–03:00 ET carried **3.6–3.7% annualised**
  in ES, >60% of the contract's whole close-to-close return, 1998–2019.
  Mechanism: dealer inventory risk ahead of the European open.
- **"The Disappearing Overnight Drift"**, *the same authors*, July 2026
  (SSRN 7035838). Tested Jan 2021 – Dec 2025: that window **"is flat."**

Our explore tranche is 2021-01-04 .. 2024-12-31 — their out-of-sample period.
`decay_check.py` tests it on our own bars, in an instrument they only mention
in passing:

```
MNQ 02:00-03:00 ET   n=1,034  t=+0.16  gross +$0.248/day  +0.21% annualised
MES 02:00-03:00 ET   n=1,034  t=-0.26  gross -$0.097/day  -0.28% annualised
      2021 +$1.635   2022 +$0.603   2023 -$2.118   2024 +$0.865
```

**We independently replicate the decay.** The documented window is dead in our
data, in NQ, which their papers never quantified.

So the 48-entry-time scan put its maximum thirty minutes after a corpse. The
plateau test says the same thing without any literature: 03:30 is a spike, not
a band — 02:00–05:00 ET has mean t = **+0.02** across 19 entry times, and the
neighbours at 03:00 (−1.54) and 04:00 (−0.05) are nothing.

**Verdict: 03:30 ET is the largest of 135 draws. DSR 0.086 against a 0.95
threshold. Not promoted.** It remains the best-attested cell in the project and
that is not the same as being real.

## 100.4 The scraped canon, scored with its own bracket

A bot pulled 25 videos (2023–2025, view-weighted), 18 mechanical, consolidated
to 14 strategies → `/tmp/gurus/strategies.json`. Their shared structure, found
independently in 6 of 14: **entry on a candle CLOSE beyond a level, stop at the
signal bar's extreme, target a fixed 1.5–2.0R.** A data-dependent stop, which
this project had never scored — every prior sweep exits on fixed time.

`guru_lab.py`, 15 cells, each run in NY am (as taught) and in ASIA/LONDON
(never claimed, but where the user trades):

```
cells clearing the project ceiling |t|=4.40 : 2   — BOTH NEGATIVE ON GROSS
   5-candle box rr1.5  ASIA     108 trades/day  t_gross -6.55  gross -$0.280
   5-candle box rr1.5  LONDON    76 trades/day  t_gross -4.77  gross -$0.317
cells with positive NET per trade           : 2 / 15  (both ORB, NY am, n.s.)
```

**I walked into research/47-the-guru-sweep.md §47.2's trap on the first run of this file** and
reported seven "significant" cells on per-trade NET t — including t = −39.50.
At 108 trades/day, $1.385/RT is $150/day of guaranteed drag and prints t = −39
regardless of what the market did. Re-scored on GROSS per day, five of the
seven evaporate. The two that survive are real and they are adverse: **frequent
breakout entries in the overnight book lose money before costs.**

Also of note: EMA9 pullback in NY am is gross-positive (+$0.903, t=+2.49) and
net-negative (−$0.482). The rule sees something; the fee is larger than what it
sees. That is the project's oldest result restated.

## 100.5 What the practitioners say, and the one number that matters

Prop-firm bot, sourced (caveat: its web tool could not reach Reddit, so this
leans on Topstep's own data, futures.io, and named traders):

- Topstep 2025 funnel, attributed to Topstep official data: **100 starters →
  17 funded → 9 ever paid.**
- Real commission log, futures.io: 109 MNQ trades, €1,091 gross, €335
  commission — **30.7% of gross.** Forum consensus puts scalping's commission
  tax at 20–30% of gross and treats it as survivable but dominant.
- Failure-mode consensus, from losers' postmortems: sizing up after a loss;
  **the trailing drawdown, not the daily limit, is what kills** — you can be up
  from your start and still bust by giving back from a peak (exactly
  90000003's death, research/99-the-50k-session.md); revenge trading after funding.
- **Globex is permitted** — Topstep's day runs 18:00 ET to 16:10 ET next day,
  the only rule is flattening before the cutoff. Fills at 19:00 and 22:00 ET
  are a liquidity question, not a rules problem.
- On that liquidity, no dissenting source: MNQ overnight spreads **2–6 ticks
  vs 1–2 RTH**, with Asia worst. Repeated recommendation: overnight Globex
  suits swing structures, **not active scalping**, because the spread eats
  tight scalp edges directly.

That last point and §100.4's ASIA/LONDON result are the same finding arrived at
two independent ways.

## 100.6 The harness, and the table that settles the size question

`demo_harness.py` — strategy → rule-enforcing `PaperBroker` → consistency
scoreboard. Metrics are now P(win day), worst day, best/total (the consistency
ratio), max DD vs room, and P(pass)/P(bust) by block bootstrap of whole days
with the MLL simulated exactly. Not total P&L.

Two things it found immediately.

**1. A tight stop inverts the 03:30 trade.**

```
S+ 0330  time exit only   P(win day) 52.8%   total  +$2,723   maxDD  $583
S+ 0330  stop 20pt        P(win day) 47.0%   total    -$291   maxDD $1,756
S+ 0330  20/40 bracket    P(win day) 47.3%   total    -$296   maxDD $1,791
```

Per-trade sd is $42.82 = 21.4 points, so a 20-point stop sits at ~1σ and noise
takes it before the drift arrives. For a drift trade the stop is not
protection, it is the thing that removes the edge. (It also raises max DD,
which is the opposite of what a stop is for.) This is research/92-it-was-never-the-hold.md from the other
side: the problem is not always holding too long.

**2. A real-but-small edge does not become a pass without ruin risk.**

```
lots    $/day   worst day   P(pass 60d)  P(bust)  P(neither)
   1   +$2.63      -$162          0.0%     0.0%      100.0%
   3   +$7.90      -$485          1.3%     1.2%       97.5%
   5  +$13.16      -$809         12.6%    16.4%       71.0%
   8  +$21.06    -$1,294         32.9%    40.8%       26.3%
  12  +$31.60    -$1,941         45.1%    51.2%        3.7%
  20  +$52.66    -$3,234         49.2%    50.7%        0.1%
  40 +$105.32    -$6,469         58.8%    41.2%        0.0%
```

At a size where the edge pays the target inside 60 days, it is a coin flip. At
a size where it is safe, it does not pay. **$2.63/day cannot be levered into
$3,000 without converting it into a gamble** — and that is the arithmetic of a
cell that is probably noise anyway.

## 100.7 Where this leaves the shift to consistency

The user's diagnosis — "big swings and wins are good and fun, but discernment
is lacking" — is right, and everything above says the lever is not discernment.

research/99-the-50k-session.md: 33 round turns, cost 248% of gross, 36% of trades cleared the
2.76-tick break-even, median capture +1.0 tick against ~8.2 ticks of noise at a
7-second hold. §100.4: the overnight book is gross-adverse to frequent entries
*before* costs. §100.5: practitioners independently name the same spread.
§100.6: the only surviving candidate needs ruinous size to matter.

The single term in `E = p·W − (1−p)·L − c·N` that this project has ever
established the sign of is **c·N**. Cost is certain, and N is the only variable
fully under the user's control. Consistency is bought by cutting N, not by
sharpening the entry.

## 100.8 Ledger and open items

Project trials 14,868 → **15,672** (387 session_lab + 135 london_drift + 15
guru_lab + the rest). Ceiling 4.38 → 4.40. The trial-count objection stays
spent: 800 new cells cost 0.02 of bar.

### 100.8.1 The second hump, closed

The 06:30–07:00 ET hump was the more plausible survivor — smoother than 03:30,
which is a spike. Run through the same four tests:

```
explore   n=1,034  t=+3.09  gross +$3.936  net +$2.551
years     4/4 positive
plateau   06:30 +2.08, 06:40 +2.14, 06:50 +3.09, 07:00 +1.44  -- a real band
cross     4/4 positive: MNQ +3.09, M2K +3.31, MES +2.99, MYM +2.07
tranche   validate  n=193  t=-1.25  gross -$6.142/trade   <-- FAILS
          vault     n= 64  t=+0.57  gross +$5.234/trade
DSR       0.026 against 0.95
```

**It fails out-of-sample**, and badly — 2025 H1–Q3 runs −$6.14/trade against an
explore fit of +$3.94. That is the one test 03:30 passed.

So the two candidates fail on opposite tests: 03:30 has the out-of-sample sign
but is a one-point spike beside a documented corpse; 06:50 is a genuine smooth
band with 4/4 instruments but inverts in 2025. Neither survives all four, and
both sit at DSR ≈ 0.03–0.09 against a 0.95 threshold. **Nothing is promoted.**

Still open:
- GEX data-availability bot had not reported at the deadline.
- `demo_harness.py` runs on history only. The live paper loop against a dead
  account is written but unexercised.
- research/96-your-fades-are-the-leak.md's fade finding remains inverted forward (33 of ~100 trades).

---

# 100b. Reproducing my own work, including my refutations

Added the same day, after being told: *"research is to be reproduced; it can be
as wrong as you have been. That's what testing and finding out how it's been
tested is for. Even for these guru rules."* Correct on both counts. Two of the
conclusions above were built on my own unexamined implementations.

## 100b.1 The guru test was a strawman, and the filters matter

`guru_lab.py` tested 3 of 14 harvested strategies and removed the filters from
all three. The 5-candle box fired **108 times a day** in Asia. Their own stated
frequencies are 1 trade/day to 3-4 trades/*week*. Testing a rule at 30x its
stated frequency with its selectivity deleted is not a test of that rule.

`guru_lab2.py` re-runs the canon with frequency caps and the stated filters
(trend strength, clean signal bar, ADR-relative candle size), and adds the nine
strategies never tested — Silver Bullet in all three windows, the 9:30
single-candle, the manipulation candle, the 4H break-and-retest.

Realised frequency now 0.34–3.25 trades/day, matching the sources. And:

| | unfiltered (guru_lab) | FILTERED (guru_lab2) |
|---|---:|---:|
| EMA9 pullback, NY am | gross +$0.903 | **gross +$1.530** |
| EMA9 pullback, ASIA | gross −$0.018 | **gross +$0.388** |
| EMA9 pullback, LONDON | gross +$0.027 | gross +$0.029 |

**The selectivity is doing real work.** My §100.4 claim that "the scraped canon
is gross-adverse in the overnight book" was an artifact of my own strawman: the
gross-adverse cells were the ones I had stripped. Retracted as stated. What
survives the fair test is narrower and different:

```
clearing the ceiling |t|=4.40 : 1
   03:00 single candle 15m rr1.5 LONDON   t_gross -4.94  gross -$3.251
positive NET per trade : 2 / 14
   Silver Bullet AM 10-11 ET rr2          net +$0.183   0.60 trades/day
   EMA9 pullback FILTERED NY am rr1.5     net +$0.145   1.64 trades/day
```

So: the London-open breakout is significantly bad, and the two best rules in
the whole retail canon, tested as taught, are worth about **fifteen cents a
trade** — positive, and indistinguishable from zero. Silver Bullet PM is the
worst cell tested (gross −$7.212, t=−2.17); the AM window is the only one of
its three that is not negative. That is a more interesting result than "it's
all nonsense," and I would not have found it with the first implementation.

## 100b.2 Two published anomalies, tested as specified, are dead here

`intraday_momentum.py`. Gao, Han, Li & Zhou (*JFE* 129(2), 2018): the first
half-hour return predicts the last half-hour return, same day, positively.
Published on SPY 1993-2013. Baltussen, Da, Lammers & Martens (*JFE* 142(2),
2021) add that the effect lives on negative-gamma days.

These are **literature-specified, not searched**, so they pay a 12-trial tax,
not a 15,686-trial one. That is the honest accounting and it makes them the
best-powered tests in the project.

```
r(09:30-10:00) -> r(15:30-16:00)    n=997  t=-1.64  gross -$4.700/day
per year                            0/4 positive
cross-instrument                    0/4 positive  (MNQ -1.64, MES -1.07,
                                                   MYM -1.12, M2K -0.63)
Baltussen conditioning, high-vol (negative-gamma proxy)   t=-0.81
```

**The effect is ABSENT, and the point estimate points the wrong way.** Precise
version, from the regression rather than the trading rule:

```
beta = -0.0295   t(beta) = -1.38   R^2 = 0.19%     (Gao et al report beta > 0)
```

t=-1.38 does not establish a negative effect; it fails to establish the
published positive one. The sign is negative in all four years and all four
instruments, which is suggestive, but the honest claim is **absence**, not
inversion. And the gamma conditioning does not rescue it: the effect is
supposed to concentrate on high-volatility days and it does not.

Machinery checked with three controls before believing any of this: a series
against itself gives rho=+1.0000; a disjoint later segment gives +0.033
(~0, correct); a segment against one containing it gives +0.475 (strongly
positive, correct). The pipeline is sound, so the result is the sample's. (Caveat: realised vol is a
proxy for dealer gamma sign, and a weak one. The GEX bot's verdict was that the
true sign is unobservable in public data at any price, so this is the best
version of that test available.)

Together with §100.3's independent replication of the overnight-drift decay,
that is **two famous intraday anomalies confirmed absent in 2021-2024** — which
is exactly the base rate McLean & Pontiff (*JF* 2016) would predict, and a
reason to treat any surviving cell here with more suspicion, not less.

The one variant that is not negative: whole-day return (09:30-15:30) predicting
the last 30 minutes, gross +$3.178/day, t=+1.11. Day-momentum rather than
first-half-hour momentum. Not significant, not promoted, but it is the version
that points the right way.

## 100b.3 My refutation of 03:30 was partly wrong

`repro_check.py` attacks my own result four ways.

**Independent data path.** Recomputed from `data/mnq_5m.json` — a different
file, 5-minute bars, with the CME-day arithmetic, session logic and entry
convention all re-derived rather than imported, so a bug could not hide in
both. On the overlapping 2021-2022 span:

```
1-minute pipeline   n=517  t=+2.91  gross +$6.123
5-minute, new code  n=517  t=+1.72  gross +$3.964     signs AGREE
```

**Entry convention.** Not an artifact of entering at the next bar's open:
signal close +3.29, next open +3.64, +1 min delay +3.86, +2 min delay +3.37.

**Seed stability.** The rotation null across ten seeds: p = 0.000–0.008, mean
0.003. Stable.

**And the claim I got wrong.** I dismissed 03:30 partly as "a spike, not a
band." Tested properly:

```
03:20-03:50 band, pooled    n=4,136  t=+3.76  gross +$2.711/day
the band WITHOUT its peak   n=3,102  t=+2.34  gross +$1.997/day
rest of 01:00-08:00                           gross -$0.210/day
```

**It is a band.** Removing the peak entirely leaves t=+2.34 across the three
neighbouring entry times, against −$0.210 for the rest of the morning. My
"isolated spike" reading was eyeballing a column, and it was wrong.

## 100b.4 What the corrected verdict actually is

The 03:30 cell now stands on: 4/4 years, 4/4 instruments, out-of-sample sign
held in both spent tranches, robust to entry convention, reproduced through an
independent pipeline, and a genuine 30-minute band rather than a point.

Against it: **DSR 0.086 against a 0.95 threshold.** It is not the documented
02:00-03:00 anomaly, and that anomaly is verifiably dead in this very sample.
The 4/4 cross-instrument result is close to ONE independent test, since the
four micros are ~0.9 correlated at a 30-minute horizon under one European-open
flow. And §100.6's size table is unchanged: $2.63/day at one contract is
0.0% P(pass in 60 days), and the size that pays is a coin flip.

So the honest verdict is **not "it is noise."** It is: a small, reproducible,
robust-to-perturbation effect that cannot be established at this project's
evidentiary bar and cannot be sized into a Combine pass without converting it
into a gamble. Those are different statements and the first one is the one I
wrote this morning. It was too strong.

`london_drift.py` and `overnight_drift.py` stand. §100.4's overnight-adversity
claim is retracted and replaced by §100b.1. §100.3's "spike beside a corpse" is
corrected to "a real band adjacent to a dead window, still short of the bar."

## 100b.5 The stability filter is worth almost nothing, and I leaned on it

`consistency_scan.py` ranks 472 ASIA/LONDON cells by **P(win day)** instead of
by |t| — the objective the account actually needs, which this project has never
searched under. Then it applies the filter that looks most rigorous:

    4/4 years net-positive  AND  P(win day) > 50%

**8 of 472 cells survive.** That felt like a result. It is not:

```
observed survivors                    : 8
null survivors (signal rotated), 40 draws : mean 6.1  median 6  range 0-14
P(null >= observed)                   : 0.400
```

Rotate the signal so no cell can carry any information, and the same filter
still returns about six survivors. Eight is the 60th percentile of noise.

**This is the most important thing in the session, and it is aimed at me.** In
§100.3 I presented "4/4 years positive" as the test that killed research/27-tranche-correction.md's
candidate and therefore as evidence *for* 03:30. Across a 472-cell scan that
test admits roughly six passes by chance. Per-year sign stability is a weak
filter — it is four coin flips, and scanning hundreds of cells buys them
cheaply. It belongs in a screening stage, never in the evidence.

What it does NOT touch: the independent-pipeline reproduction, the
entry-convention robustness, or the cross-instrument agreement. Those are
different attacks and 03:30 still passes them. But the year-stability leg of
the argument is now worth close to zero, and I had it carrying weight.

## 100b.6 What the consistency scan says about ASIA specifically

Of the 8 survivors, **seven are LONDON** (03:30, 06:30, 06:45, 07:30) and
exactly one is ASIA (02:15 ET, hold 120, t=+1.31). The user's actual fill times
— 19:01 and 22:05 ET — are in the emptiest stretch of the scan.

And the best consistency cell by P(win), 06:30 LONDON hold 60 (56.1% win, 4/4
years, net +$2.806), **fails out of sample**: validate n=193, P(win) 46.1%, net
−$10.201/day. That is the same failure the 06:50 hump showed in §100.8.1, which
is consistent — they are the same hump.

```
ASIA 18:00-03:00 ET, 24 entry times x 4 holds x 2 directions
  cells clearing the project ceiling : 0
  cells surviving the stability filter : 1  (and the filter admits ~6 from noise)
```

**The Asia session, scored 192 ways, supports nothing.** That is the most
directly actionable line in this note: it is not that the trader is reading
Asia badly, it is that the scan finds no time-of-day structure there to read,
while London — which they are not awake for — carries whatever weak structure
exists. Combined with §100.5's spread evidence (Asia worst, 2-6 ticks vs 1-2
RTH), trading 19:00-22:00 ET means the thinnest book and the emptiest signal.

## 100b.7 The user's own window, scored exhaustively

18:30-23:00 ET, 10 entry times x 4 holds, direction chosen to favour each cell:

```
best |t| = 2.40   (22:00 ET, hold 15, short, 1/4 years positive)
ceiling for these 40 cells ALONE          : 2.72
ceiling at the project ledger of 16,158   : 4.40
clears neither.
```

And the direction was picked after seeing each cell's mean, which inflates
every |t| in that table further. Year-stability is 1/4 or 2/4 on nine of the
ten leaders.

**There is nothing in the 19:00-22:00 ET window.** Not a weak edge, not a
decayed edge — no structure the scan can find at any hold from 15 to 120
minutes, in either direction. That, plus §100.5's spread evidence (Asia is the
widest book of the day at 2-6 ticks), is the complete answer to "should I trade
these hours": the book is at its most expensive exactly where the signal is at
its thinnest.

## 100b.8 Session ledger

Trials 14,868 -> **16,158**. Ceiling 4.38 -> 4.40. 1,290 cells logged to
`results/globex_trials.jsonl`. New: `globex_bench.py`, `session_lab.py`,
`london_drift.py`, `overnight_drift.py`, `decay_check.py`, `guru_lab.py`,
`guru_lab2.py`, `demo_harness.py`, `intraday_momentum.py`, `repro_check.py`,
`consistency_scan.py`.

Corrections made to my own work, in order of how much they mattered:
1. §100b.5 — per-year stability admits ~6 of 472 cells from pure noise; I had
   cited it as evidence.
2. §100b.1 — the guru rules were tested without their filters, at 30x their
   stated frequency. The "gross-adverse canon" claim is retracted.
3. §100b.3 — "a spike, not a band" was wrong; it is a band.
4. §100b.2 — "the sign is inverted" overstated t=-1.38; the claim is absence.
5. §100.2 — the original family null was vacuous by construction.
6. A dead `np.where(inv[:,None]==inv[:,None], ...)` broadcast to n x n and
   OOM-killed a process with no traceback, producing an empty result twice
   before I looked for it.

---

# 100c. The second harvest: two overnight claims with numbers attached

A second scrape targeted the gap that mattered — overnight/Globex strategies,
which the first pass had essentially none of. 20 strategies, 39% discard rate,
`/tmp/gurus2/strategies2.json`. Two of them are precisely checkable.

## 100c.1 The "73% sweep" is real-ish and anti-informative

Claim: mark the Asian range 20:00-02:00 ET. During 02:00-12:00 ET, if the AR
**low** breaks first, there is a **~73% chance the AR high also breaks** that
day, and vice versa. Source says "after running the data", gives no trade
count, no date range, no method, and states it is for US30 and explicitly not
validated on NQ.

This is the best kind of claim — a bare conditional probability, no discretion,
checkable exactly. `asian_range.py`, 1,034 days:

| sym | P(hi breaks \| lo broke first) | P(lo \| hi first) | claimed |
|---|---:|---:|---:|
| MNQ | 62.5% | 60.2% | ~73% |
| MES | 59.1% | 57.3% | ~73% |
| MYM | 64.4% | 58.8% | ~73% |
| M2K | 65.9% | 65.7% | ~73% |

Below the claim everywhere. **But the magnitude is not the point.** The number
the claim has to beat is the unconditional one:

```
P(AR high breaks at all, 02:00-12:00) = 82.9%
P(AR low  breaks at all, 02:00-12:00) = 78.0%
```

A ten-hour window against a six-hour range breaks some side almost always.
Conditioning on "the low broke first" moves P(high breaks) from 82.9% to
62.5% — **a lift of −20.4 percentage points.** The conditioning does not add
information, it *removes* it, and in the obvious direction: days whose low goes
first are days that trended down, which makes the high *less* likely to go.

The claim is stated as though 73% were impressive. Even taken at face value it
would have been worse than doing nothing. That is a more useful refutation than
"the number is wrong" — the number is roughly right for the wrong quantity.

## 100c.2 The London FVG model, and my second strawman of the day

The best-evidenced item in either harvest: DAX London-session FVG continuation,
02:00-04:00 ET — displacement → fair value gap → pullback into it → close
through the opposing candle body → enter, stop beyond the pullback extreme,
fixed 2R, breakeven at 1R. Author's H1-2025 backtest: 72 trades, 60% WR, ~43R.
A Q1-2026 backtest (~30R) and two independent community backtests agree.
Claimed **15-19 trades/month**.

My first implementation fired **196.9 trades per month.** Ten times the rate.
Having spent the afternoon writing §100b.1 about exactly this, I did it again.

So: calibrate the displacement filter until the frequency matches, *then* judge.

```
disp x ATR   trades/mo      n    win%   meanR   net/trade  t_gross
       1.5       196.9  9,693   24.7%  -0.011   -$1.486     -0.50
       2.5        43.9  2,160   24.0%  -0.026   -$1.628     -0.63
       3.5        10.4    513   19.5%  -0.154   -$3.359     -2.55   <- their rate
       4.5         3.3    162   19.1%  -0.167   -$2.515     -0.74
```

At the source's own frequency: **−0.154R per trade against the +0.60R their
backtest implies** (43R / 72 trades). t_gross −2.55, short of the 4.40 ceiling.

Two honest caveats, both of which cut toward the source:
- **Win rate is not comparable.** They count 19 of 72 as break-even and exclude
  them; my BE exits land a hair below entry after cost and count as losses. The
  mean-R comparison is the fair one; the 19.5% vs 60% is not.
- **They backtested DAX. I have no DAX data.** This is evidence about MNQ in
  that window and is *not* a refutation of their result. The author explicitly
  frames DAX as the instrument that moves with conviction off the European open
  and says it does not transfer to forex; MNQ may be another non-transfer.

A genuine test of this claim needs DAX 1-minute bars, which we do not have. It
is the single most worthwhile data purchase identified today — cheaper and more
decisive than the $160-480 of options data the GEX branch would need.

## 100c.3 Also harvested, not yet tested

- **The "news candle 50% level" primitive** — mark the release candle
  (08:30 ET, or the 14:00 ET FOMC 30-minute candle), treat its range as a
  no-trade zone, trade the first close beyond its extreme. Appeared in **three
  unrelated sources independently**, which is the strongest convergence signal
  in either harvest. Untested; it is the top of the queue.
- **Globex open (18:00 ET) break-and-retest** of the reopen print.
- A promoter's own backtest of a GlobeEx supply/demand model reporting ES 62.5%
  WR, Dow 50% (n=9), and **NQ unprofitable over 31 trades** — a rare published
  negative, and on our instrument.

---

# 100d. The literature catalogue, and the end of the 03:30 cell

20 published effects catalogued (`/tmp/lit/anomalies.json`). Three tested
exactly as specified; then the catalogue's second European-open paper forced a
decomposition that finishes the candidate off.

## 100d.1 Three specs, tested as written

**Baltussen et al, r_ROD — I tested the wrong variable this morning.** Their
predictor is the REST-OF-DAY return: *prior close* to 30 minutes before today's
close, which includes the overnight gap. §100b.2 used a 09:30 anchor and
dropped it. Corrected:

```
n=967   rho=+0.0174   R^2=0.03%     (paper: R^2=2.45%, held in BOTH halves 1974-2020)
trading it: t=+0.78   gross +$2.282/day   net +$0.897   win 50.7%
per year   2021 +0.69   2022 +1.84   2023 -0.26   2024 -0.91
```

The **sign is right** — this is the one entry whose direction survives here —
but R² is 0.03% against a published 2.45%, roughly eighty-fold smaller, and the
last two years are negative. The most decay-resistant effect in the catalogue is
worth about ninety cents a day before you account for having looked.

**Heston-Korajczyk-Sadka same-half-hour continuation** (time-series extension,
not their cross-sectional claim): 46 intervals, **mean t = −0.080, 23/46
positive**, best |t| 2.70 against a 2.77 ceiling. Pure scatter. No continuation.

**Bondarenko & Muravyev, the ~4-hour European-open window.** This one mattered,
because §100.3 treated "the European open effect" as a single thing. It is not:
Boyarchenko's dead window is 02:00-03:00, and Bondarenko's is a broader ~4-hour
bracket with a reported Sharpe of 1.6. Our band sits in the second, not the
first. So I checked it:

```
01:00-05:00   t=+0.66   +1.95% annualised
02:00-06:00   t=+0.15   +0.46%
03:00-07:00   t=+0.41   +1.18%
our full CME day 18:00->15:59                +9.88% annualised
```

The paper's claim is that this window earns *essentially the entire* 24-hour
return. Here it earns about a fifth of it. Not confirmed — but I had to check
it before the "corpse" argument in §100.3 was allowed to stand, and that
argument was aimed at the wrong paper.

## 100d.2 The decomposition that ends it

Testing Bondarenko surfaced an inconsistency I could not explain: the window
03:20→03:50 returns **+$0.359/day**, while 03:31→04:01 returns **+$4.853**.
Two 30-minute windows overlapping by 19 minutes cannot differ thirteen-fold
unless the effect is concentrated somewhere narrow. Minute by minute:

```
03:20-03:45   cumulative runs NEGATIVE, bottoming at -$1.71
03:30 itself  -$0.874/day   t=-2.64      <- the entry minute is NEGATIVE
03:50-04:01   +$2.411/day   t=+3.21      <- the entire result lives here
```

**The 03:30 cell does not work because of 03:30.** It works because a 30-minute
hold from 03:31 happens to *contain* 03:50-04:01. The entry time I have been
naming for two rounds of this note is, on its own, one of the worse minutes in
the window.

So the real object is an 11-minute slot. Is that slot special?

```
every 10-minute slot in the CME day, one per starting minute : 1,370 scored
our slot 03:50-04:01   t=+3.21   RANK 15 OF 1,370   98.9th percentile
slots with t > +3.21                                        : 15
distribution of t across slots   mean +0.095   sd 1.165   max +4.43
```

Adjacent slots share 10 of 11 minutes, so 1,370 slots are roughly
1440/11 ≈ 131 independent ones. At 131 independent draws you expect about 1.3
above the 99th percentile; we observe ~1.4 independent slots above t=3.21.
**It is exactly the chance rate.**

And the top-ranked slot is the tell. **06:50-07:01, t=+4.43** — the largest in
the entire day, the only one clearing this scan's own 3.80 ceiling. It is the
same 06:50 hump that fails out-of-sample at −$6.14/trade (§100.8.1) and
−$10.20/day (§100b.6). The biggest in-sample slot in 1,370 is the one that
breaks hardest out of sample. That is what overfitting looks like when you can
see all of it at once.

## 100d.3 Final verdict on the candidate

**The 03:30 ET cell is a selection artifact.** Not "small but real", not
"robust but unfundable" — an artifact. The chain:

1. its returns are not at 03:30; they are in a separate 11-minute slot
2. that slot ranks 15 of 1,370, at the chance rate for its own scan
3. the slot that beats it fails out-of-sample worse than any cell tested
4. DSR 0.086 against 0.95

This supersedes §100b.4, which called it "a small, reproducible,
robust-to-perturbation effect." The reproduction results in §100b.3 stand — it
*is* robust to pipeline, convention and seed. All that established was that the
artifact is computed consistently. Reproducibility is not validity, and I
conflated them.

Three framings of this cell were published in this note over one session:
"largest of 135 draws" (§100.3), "a real band, still short of the bar"
(§100b.4), and now "a selection artifact whose returns are not even at the
named time." The second was the worst of the three, and it was the one written
after being told to reproduce more carefully — the extra work made the claim
*stronger* rather than more careful, which is the failure mode to watch for.

---

# 100e. Testing everything left, and the one thing that did not die

Asked to test all untested claims. Two catalogues, 54 harvested strategies and
20 published effects. Everything not requiring a release calendar was run;
FOMC/CPI/NFP/PPI dates for 2021-2025 are being collected separately because
`harness/calendar.py` covers 2026 only and warns, correctly, against
extrapolating the schedule backwards.

## 100e.1 Two batches, 35 cells, zero survivors

`untested_lab.py` (22 cells) and `untested_lab2.py` (13 cells). Calendar
effects, the Lou-Polk-Skouras overnight/intraday decomposition, levered-ETF
close flow, and the last of the retail canon: Globex 18:00 break-retest, Asian
range SD reversion, the MACD zero-line cross, VWAP pullback in three sessions,
the 10AM reversal, SMC structure-break + fib, EMA 8/9/13 with confirm bars, the
"base hits" fixed-target overlay, and the 3AM London key-time model.

**Zero of 35 clear the ceiling |t| = 4.40.** Best absolute is SMC
structure-break + 0.618 fib in NY am at t_gross = +1.84 (net +$0.725/trade).

Lou-Polk-Skouras does not transfer: ON→ON continuation is *negative* (t=−0.58),
and the cross-period reversal ON→ID is +0.63. Their result is cross-sectional
across stocks; the time-series version on one index future carries nothing.

## 100e.2 The geometry identity, confirmed to four decimals by accident

The "base hits" overlay — a fixed 10-point target against a 25-point stop —
produced a **71.4% win rate in NY am and 68.9% in Asia.**

research/87-geometry-is-frequency.md's identity says P(target before stop) = S/(S+T) at zero drift.
25/(25+10) = **0.7143**. Observed 0.714.

A 71% win rate is not skill and not a finding. It is the stop being 2.5x the
target, and the cell is still net-NEGATIVE (−$1.308/trade) because E[gross] = 0
and cost is not. This is the cleanest empirical confirmation of research/87-geometry-is-frequency.md the
project has, and it arrived from a retail rule that advertises the win rate as
its selling point.

## 100e.3 Three detector bugs, all found by chasing an implausible number

- `max(minute-of-day) < 900` to find early-close holidays returned **zero for
  every day**. The CME day wraps midnight, so evening bars carry mod 1080-1439
  and the max is ~1439 always. Correct detector: no bars in 14:00-16:00 ET.
- Before fixing it I suspected the *data*. Checked directly: the 20 US holidays
  with a 13:00 ET close have exactly **1,140 bars** each (19 hours, 18:00→13:00)
  and **zero** bars after 13:00, with no zero-volume fills anywhere. The data was
  right and my detector was wrong — worth recording, because the instinct to
  blame the data first is how a real bug survives.
- Weekday distribution checked for phantom days (a Friday 18:00 bar would
  create a Saturday): Mon 205, Tue 209, Wed 207, Thu 208, Fri 205, no weekend
  days. Clean.

## 100e.4 The pre-holiday effect is the best result in this project

Ariel (1990): the session immediately before an exchange holiday returns 9-14x
the mean of all other days. Decay status per *Critical Finance Review*: largely
became a small-firm effect out of sample.

Detected from the data itself — 36 early-close sessions plus 8 genuine
calendar gaps gives **44 pre-holiday sessions** in 1,034 days. Holiday dates are
published years ahead, so there is **no look-ahead** in this rule at all.

```
pre-holiday      n= 44   mean $+110.35/day   MEDIAN $+110.25   win 70.5%   t=+2.38
all other days   n=961   mean  $+11.30/day   median  $+23.00   win 52.9%   t=+0.85
ratio 9.76x   (Ariel: 9-14x)      difference t = +2.05
```

The standing project rule is to drop the tail before believing any positive.
Doing so **strengthens** it, which is not how outlier-driven results behave:

```
median $+110.25 vs mean $+110.35   -- the distribution is not skewed at all
drop top+bottom 1   n=42  mean $+108.24  t=+2.68
drop top+bottom 2   n=40  mean $+105.58  t=+2.91
drop top+bottom 3   n=38  mean $+105.04  t=+3.17
largest single day = 19% of the total, and removing it raises t
per year   2021 +$139 / 2022 +$64 / 2023 +$107 / 2024 +$136   4/4 positive
cross-instrument  MNQ 9.76x (t=2.38), MES 9.95x (t=2.56), MYM 5.06x, M2K +
```

**And the attack it does not pass cleanly.** 44 days drawn at random from this
same sample:

```
random 44-day subsets (400 draws): mean $+16.94  sd $61.26
P(random subset mean >= $110.35) = 0.077
```

So which null is right? If I had gone hunting for special days, 0.077 is the
answer and this fails. But I did not — **Ariel specified these days in 1990 on
1963-1982 data**, which makes this a single pre-registered test, and by that
standard the difference test (t=+2.05, p≈0.04) is the right one. It sits
exactly on the boundary between the two readings, and n=44 is small.

Honest verdict: **suggestive and not established.** It is the only cell in
16,193 that survives the outlier attack, the per-year attack and the
cross-instrument attack simultaneously, with a magnitude matching a published
prior almost exactly, and no look-ahead. It is also 11 trading days a year.

The economics, at one contract: ~11 days/year x $110 = **~$1,210/year**, against
a $3,000 target. It cannot pass a Combine on its own. What it is good for is
the thing this whole note has been circling — it is a very low-N rule, and
research/100-the-tape-we-never-tested.md §100.7 established that cutting N is the only lever with a known
sign. A rule that trades eleven times a year is the correct shape even if its
edge is marginal.

**What would settle it:** the 2025 tranches (validate + vault) contain ~11 more
pre-holiday sessions, and the effect is pre-registered enough to be read once,
in writing, before looking. That is the single cleanest open test in the
project and it has not been spent.

## 100e.5 The pre-registered out-of-sample read

Spec written to `results/preholiday_preregistration.json` and timestamped
BEFORE looking, including the power calculation and the decision rule, so the
result could not be re-framed afterwards. The registration states plainly:
*n will be ~12, expected t ~1.25 even if the effect is real, so this test
cannot confirm — only refute.*

```
validate  n= 9   mean $ +67.22   median $ +98.00   other $+47.86
vault     n= 4   mean $+193.75   median $+160.00   other $-26.28
POOLED    n=13   mean $+106.15   median $ +99.50   t=+1.01   win 69%
                 other days n=236  mean $+29.01    ratio +3.66x
explore   n=44   mean $+110.35   median $+110.25   t=+2.38   win 70.5%
```

**The sign held and the magnitude is almost identical: +$106.15 against an
explore +$110.35, inside the pre-registered +$40..+$180 band, with a 69% win
rate against 70.5%.** t=+1.01 confirms nothing, exactly as registered.

(The vault "ratio −7.37x" is an artifact of a negative denominator — non-
pre-holiday days averaged −$26.28 in Q4 2025 — and should be ignored. The
level, +$193.75, is the meaningful number there.)

Pooled across all 57 pre-holiday sessions, 2021-2025: **~$109/day, ~70% win
rate, no look-ahead, sign stable across two tranches, four years and four
instruments, and robust to dropping the tail.**

That is the strongest evidentiary position anything has reached in this
project. It is still not an established edge:

- n=57 total, and the random-44-day null on explore gave p=0.077
- ~11 trading days a year, so ~$1,210/year at one contract — it cannot pass a
  $3,000 Combine on its own
- the *Critical Finance Review* follow-up says the index-level version of this
  effect largely decayed to a small-firm effect, which is evidence against
- and this note has already recorded three wrong verdicts on a different cell
  in a single session, all of them in the direction of believing too early

What makes it different from every other cell here is the combination: a prior
specified in 1990 on unrelated data, no look-ahead by construction, a magnitude
that matched the published 9-14x range before I had any out-of-sample number,
and an out-of-sample mean within 4% of the in-sample one. Nothing else in
16,219 trials has that shape.

**Next read should be 2026**, which is genuinely untouched, and by then the
forward sample will have added ~11 more sessions. Registered here rather than
run, because spending it now would buy almost nothing: n would go from 57 to
~68 and the power problem would not move.

---

# 100f. The event claims, on verified dates

`harness/calendar.py` covers 2026 only and warns against extrapolating the BLS
schedule backwards. So the dates were collected from primary sources and
cross-validated between two independent page families: **40 FOMC statements**
(every one confirmed "For release at 2:00 p.m.", no time exceptions 2021-2025),
**59 NFP, 59 CPI, 58 PPI. Unverified: none.** Archived to
`data/macro_releases_2021_2025.json`. The 2025 gaps are real — the Oct 1 -
Nov 13 shutdown caused BLS to permanently skip the October-reference release
for all three series, and the rescheduled dates were announced on short notice
and were not knowable ex ante.

`event_lab.py`, 11 cells. **Zero clear the ceiling.** Three results matter.

## 100f.1 The primitive three gurus agreed on loses money

The "news candle 50% level" — mark the release candle, treat its range as a
no-trade zone, take the first close beyond its extreme, stop at the other
extreme, 2R. **Three unrelated sources converged on this independently**, which
was the strongest convergence signal in either harvest and the reason it was
top of the queue.

```
08:30 CPI          n= 46   mean  -$44.29/trade   t=-2.00   win 30.4%
08:30 NFP          n= 47   mean  -$62.87         t=-2.33   win 25.5%
08:30 CPI+NFP+PPI  n=140   mean  -$37.23         t=-2.95   win 30.0%
14:00 FOMC         n= 32   mean -$104.70         t=-2.49   win 25.0%
```

Negative in all four, on gross, at a 25-30% win rate. Breaking out of a release
candle is a loser: the range gets set fast, the extremes are where liquidity
was taken, and the close beyond it is the end of the move rather than the start.
Three independent people teaching the same losing rule is a fact about how
retail consensus forms, not about the market.

## 100f.2 Two famous event effects, and both are 2022

**Lucca & Moench pre-FOMC drift** (+49bp since 1994; Kurov et al 2020 report it
disappeared post-2011) looked alive at first:

```
pre-FOMC 24h drift   n=32  mean +$141.08  median +$77.25  t=+2.19  win 68.8%
same window, non-FOMC days (control)  n=750  mean +$5.65  t=+0.38
```

A 25x ratio to control, and dropping the tails raises t (2.19 -> 2.63). But:

```
per year   2021 -$25   2022 +$329   2023 +$75   2024 +$186
OOS        validate n=6 mean +$14.08 (t=0.22)   vault n=2 mean -$12.50
```

**Savor & Wilson announcement-day premium**: +$46.36 vs +$7.95 control, t=1.27
— directionally right, not significant. **Cieslak et al FOMC even-week
premium**: even +$20.67 vs odd +$5.10 — even beats odd as claimed, but odd
weeks are supposed to be NEGATIVE and are not, and t=1.15.

**CPI/NFP release straddle** was the most tempting: mean +$58.58/event,
t=+2.95, and it survives tail-dropping (t stays 2.7-3.1). Then the same shape:

```
per year   2021 +$30   2022 +$192 (t=3.51)   2023 -$6   2024 +$19
OOS        validate n=18 mean -$8.55   vault n=4 mean +$52.64
```

## 100f.3 The common cause, and why it matters

Both effects load on the same single year:

```
realised 1-minute vol by year   2021 0.82x   2022 1.30x   2023 0.84x   2024 1.04x
pre-FOMC drift                  -$25        +$329        +$75        +$186
CPI/NFP straddle                +$30        +$192         -$6         +$19
```

2022 is the aggressive rate-hiking year and the highest-volatility year in the
sample by 30%. Two *independent* macro-event strategies both concentrating
their entire result in it is evidence for a **volatility regime**, not a
structural effect. An event trade pays when macro moves markets; 2022 is when
macro moved markets. Out-of-sample 2025 gives ~0 for both.

This is a more useful finding than either individual refutation, because it
predicts what else will fail: **any event-conditional rule tested on
2021-2024 will inherit a 2022 result and look better than it is.** The fix is
to report per-year before reporting pooled, which this note now does by default.

## 100f.4 And the contrast that makes the pre-holiday cell interesting

The straddle and the pre-holiday effect have almost identical pooled economics
— roughly $1,200-1,400/year at one contract. They have opposite shapes:

```
                    win%    median      top-3 share   per-year        OOS
CPI/NFP straddle    35.4%   -$25.52     33% of total  1 of 4 years    ~0
pre-holiday         70.5%  +$110.25     19% of total  4 of 4 years    +$106
```

The straddle is a positive-mean lottery whose median outcome is a loss and
whose profit is one year and three events. Against a trailing MLL that ratchets
on end-of-day balance, a 35% hit rate is the wrong shape *regardless of its
mean* — which is exactly the metric shift this session was asked for, arriving
at a concrete decision rather than a principle.

---

# 100g. Do they combine? And what is actually left?

Prompted by the right objection: every cell above was tested ALONE. Confluence
is the most repeated idea in the retail canon and the one structural idea this
project had never tested. It is also sound statistics — k independent signals
each at t scale to sqrt(k)*t — so "nothing works individually" does not settle
it.

## 100g.1 The ensemble, built to avoid laundering overfitting

Members fixed by ORIGIN, not performance: only signals whose definition came
from published literature or the guru harvest before any result was seen. That
excludes 03:30, 06:50 and every consistency-scan survivor — all found by
searching this tape. The ensemble is therefore ONE pre-specified construction.

```
A pre-holiday (Ariel 1990)          n= 44  +$110.35  t=+2.38
B announcement day (Savor-Wilson)   n=173   +$46.36  t=+1.27
C FOMC even week (Cieslak et al)    n=537   +$20.67  t=+1.15
D r_ROD -> last 30m (Baltussen)     n=967    +$2.28  t=+0.78
E turn-of-month (Ariel/Lakonishok)  n=188    +$3.89  t=+0.13
```

**And the correlation matrix answers the question immediately: rho(A,C) =
rho(B,C) = rho(C,E) = +1.00, exactly.** Verified: on the 24 days where A and C
both fire, `max|A - C| = 0.0000000000`.

A, B, C and E are **the same trade** — long the full CME day — differing only
in which days they fire on. Two of them active on the same day hold an
identical position. Only D is structurally distinct (rho(A,D) = 0.019).

So sqrt(k) scaling cannot apply, and combining does not help — it hurts:

```
best single member (A)              t = +2.38
A + D (the only distinct pair)      t = +1.98
A + B + C + E (all full-day)        t = +1.43
equal-weight, any member active     t = +1.57   mean +$10.39/day
confluence: >= 2 members active     t = +1.44
confluence: >= 3 members active     t = +1.08
sqrt(5) x mean individual t         t = +2.55   <- perfect independence
OUT OF SAMPLE 2025, equal-weight    t = +0.09   mean +$1.41/day
```

**Adding four weak correlated signals to one decent one dilutes it.** That is
what confluence does when the components are not independent — and retail
confluence stacks indicators that are all functions of the same price series,
which is the same failure in a more disguised form. Out of sample the whole
construction is worth $1.41 a day.

So: tested, and no. Not even intermingled.

## 100g.2 What that leaves, stated precisely

The market side is a guess. 16,230 trials say so and the ensemble test closes
the last route. But two things follow that are NOT "hedge and hope":

**A guess is not free.** Every round turn costs $1.385/contract, so a guesser's
expectation is strictly negative and scales with N:

```
round turns   total cost   as % of the 50K's remaining $1,268.90 room
          1        $1.39     0.1%
         50       $69.25     5.5%
        200      $277.00    21.8%
```

200 round turns burns a fifth of the room before the market does anything.
A coin flip is fair; this is a wheel, and the house edge is the fee.

**The account is a separate game with a solved optimum.** Dubins & Savage
(1965): in a sub-fair game with a target, the optimal policy is BOLD PLAY —
fewest, largest bets. That is a theorem, not a market opinion, and it is the
one part of this project that never needed an edge. `the_actual_game.py`
computes it on the real 50K parameters:

```
policy                       lots  stop  tgt   P(pass)  P(bust)   no-ratchet
timid: 1 lot, 20/20 ticks       1    20   20      0.0%   100.0%        0.0%
moderate: 5 lots, 40/40         5    40   40      0.4%    99.6%        0.4%
bold: 10 lots, 60/60           10    60   60      8.9%    91.1%       13.1%
boldest: 20 lots, 100/100      20   100  100     20.2%    79.8%       28.3%
OPTIMUM: 12 lots, 160/320      12   160  320     26.3%    73.7%
```

**Timid play is 100% bust.** Not 99% — every one of 40,000 simulated paths
died. The mechanism: every winning day raises the floor by what you won (until
it locks at $<REDACTED>), so small wins convert room into a higher floor instead of
accumulating, while the fee grinds. The box closes before the target arrives.
That is arithmetic, not luck, and it is what killed 90000003.

The `no-ratchet` column is the price of the trailing drawdown alone: **8.1
percentage points** at the boldest policy (28.3% -> 20.2%).

## 100g.3 A ceiling violation that turned out to be real

The first run showed P(pass) 27.1% against a fair-game ceiling of
room/(room+need) = 25.4%, which is impossible with cost. The first cause was a
genuine bug — I had omitted the floor ratchet entirely, the single most
account-relevant mechanic in the rule set. Fixed.

It still exceeded the ceiling, and that one is NOT a bug:

```
optimum 12 lots 160/320
   mean final | PASS  $<REDACTED>   overshoot  +$386.77 above the target
   mean final | BUST  $<REDACTED>   UNDERSHOOT -$285.50 BELOW the floor
   E[final] $<REDACTED> vs start $<REDACTED>   drift -$63.59  (<=0, correct)
   overshoot-corrected ceiling = 27.4%,  measured P(pass) = 26.3%
```

room/(room+need) is the ceiling only if you stop EXACTLY at both boundaries.
With 160-tick stops at 12 lots you blow THROUGH the floor and end $285 below
it. P(pass) rises above 25.4% precisely because busting costs more than the
room you had — **the firm absorbs the overshoot.** Account 90000002 died
exactly this way: balance −$501.32 against a −$500 floor, stop filled through
it. Bold play buys probability partly with a deficit that is never repaid,
which is also why the rule set caps size at all.

## 100g.4 The honest summary

- direction: unpredictable with these tools. Settled.
- confluence: tested, dilutive, because the components are the same trade.
- cost: the only term with a known sign, and it scales with N.
- the account: a solved gambling problem whose optimum is few large bets.
- the DLL caps boldness at lots x stop x $0.50 <= $1,000.
- best achievable P(pass) from here: **~26%**, at 73% risk of busting.

"Hedging guesses at the graphs" is what the market side amounts to. The part
that is not a guess is how many times you do it, how large, and when you stop —
and those three decisions move P(pass) from 0% to 26%, which is the entire
difference available.
