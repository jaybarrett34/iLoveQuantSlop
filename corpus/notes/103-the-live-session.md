# 103. The live session — bot2 armed, unattended

Started 2026-09-15 ~03:40 CT. This note is APPENDED TO by a 15-minute cron
through the night. Findings, not status.

## 103.1 What is running, and how to restart it

```
depth_recorder.py --minutes 420        per-second book: OFI, bid/ask, sizes
shadow_governor.py --every 300 --minutes 780   governor verdicts on real fills
run_session.py                         shadow -> auto-arms 08:30 CT
  └─ bot2.py --every 30                the bot itself
```

Restart, if a tick finds one dead:

```bash
cd ~/Projects/trade-tape
nohup .venv/bin/python -u depth_recorder.py --minutes 420 > logs/depth_live.log 2>&1 &
nohup .venv/bin/python -u run_session.py > logs/run_session.log 2>&1 &
nohup .venv/bin/python -u shadow_governor.py --every 300 --minutes 780 > logs/shadow_gov.log 2>&1 &
```

## 103.2 The trade window was computed, not chosen

The first version of this armed at 08:30 CT because that is the NY open —
an unjustified constant, which is the exact failure mode this project has
spent two days cataloguing. Redone properly.

With no directional edge, the defensible criterion is **movement available per
unit of cost**: median |30-minute move| in ticks, divided by (2.44 ticks of
measured fees + the measured median spread for that window).

```
window ET      spread   cost   move30   move/cost
09:30-10:00      2.00   4.44    152.0      34.23   <<< best
09:00-09:30      2.00   4.44    123.0      27.70
10:00-10:30      2.00   4.44    123.0      27.70
10:30-11:00      2.00   4.44    106.0      23.87
08:00-08:30      2.00   4.44     65.0      14.64
07:00-07:30      2.00   4.44     42.0       9.46
```

By ET hour across the whole day, 09:00 leads at 28.83 and 23:00 is last at
4.28. **The hours the account has actually been traded — 20:00-22:00 ET —
score 6.53.** That is 5.2x worse than 09:30 on the only metric that matters
when direction is unpredictable.

So the armed window is 09:30-10:00 ET = 08:30-09:00 CT = 07:30-08:00 MST. Same
clock time as the naive version, now with a reason.

## 103.3 A correction: the spread claim was wrong

I have repeated, several times, that overnight spread runs 2-6 ticks against
1-2 in RTH. That came from a research agent's summary of practitioner sources,
not from measurement. **My own depth corpus does not support it:**

```
RTH 09:30-16:00        median spread 2.00 ticks   (n=177,516)
overnight 20:00-02:00  median spread 2.00 ticks   (n= 19,312)
```

Spread is ~2.00 ticks at nearly every hour. The hours differ in **movement**,
not in spread. So the case against the overnight session is not "the book is
wider" — it is "there is nothing to capture, at the same cost". That is a
weaker-sounding claim and the correct one.

(Caveat: 18:00 and 19:00 ET have no depth coverage at all — the recorder's
launchd job starts 06:25 CT. Spread in those two hours is unmeasured, and the
first fills on the dead account were at 19:01 ET.)

## 103.4 The bot traded itself, and the path works

03:36:07 CT, autonomous, through bot2's own decision layer:

```
signal    m1-1 m15-1 h1-1 d1-1   agreement -1.00   m1 z=-1.48   conviction 0.37
sent      sell x1  (governor allowed 6; hard cap 1)
filled    29,278.25
closed    45s later at 29,275.75
result    +$3.78 net,  governor recorded, consec_losses 0
```

Full path verified live: decide → size → place → hold → close → reconcile →
governor update. **+$3.78 is one trade and is noise.** The 4/4 rule measures
net -$0.940/trade over 24,726 non-overlapping explore samples at a 49.0% hit
rate. A winning trade is not evidence and will not be reported as any.

## 103.5 Slippage, book-matched, from an order this process placed

The 03:15 test could not measure slippage — no recorder was running, so the
only reference was a stale 1-minute bar close. This time the recorder was up:

```
03:36:07  sell  29,278.25   bid 29,278.50  ask 29,279.00   Δ0.4s   +1.00 ticks
03:36:52  buy   29,275.75   bid 29,276.00  ask 29,276.50   Δ0.5s   -3.00 ticks
                                              round turn   -2.00 ticks = -$1.00
```

The buy filled **three ticks inside the ask** — price improvement. Round-turn
slippage is NEGATIVE, so the all-in cost was $1.22 − $1.00 = **$0.22**, against
the $1.385 assumed in `harness/costs.py`.

Two fills cannot update a constant. But the SIGN independently reproduces
research/91-cheaper-cost-is-not-a-discovery.md, which found that matching to the book gave −2 ticks where the stale
bar-close method had given +7. That is now confirmed twice, by different
methods, on different size. **Slippage measured against bar closes is wrong in
a known direction, and this project's cost constant is probably conservative.**

## 103.6 Governor: 21 unit tests, and two real bugs they caught

`tests/test_governor.py`, all passing. Each asserts a property that would cost
an account if it broke silently. Two encode bugs that were actually present:

- `test_size_respects_loss_budget` — the first governor returned 68-100 lots
  each risking the entire DLL while simultaneously budgeting 45 trades. Two
  statements that cannot both be true.
- `test_ratchet_only_moves_up` — an earlier simulation omitted the floor
  ratchet and produced P(pass) ABOVE the fair-game ceiling, which is
  impossible.

Also fixed from a ResourceWarning the tests surfaced: `risk_governor` reopened
`stop_by_hour.json` on every `decide()` — every 30 seconds in bot2's loop —
without closing it. A leaked descriptor per call exhausts the table on a long
run. That is exactly what unit tests are for and it would not have been found
by reading.

## 103.7 Standing caveats for the morning

- the 4/4 alignment rule is **not an edge**: net -$0.940/trade, 49.0% hit
- the account-level Auto OCO width is **unverified**; bot2 sends naked market
  orders and relies on it as the stop
- ACCOUNT_C's floor ($<REDACTED>) and target ($<REDACTED>) are **assumed from the
  product SKU**, not dashboard-confirmed
- an adversarial review of bot2 was commissioned and its findings, if any
  arrived, are appended below

---

## 103.8 Adversarial review, 03:52 CT — one finding could have cost real money

A fable-model reviewer was given `bot2.py`, `risk_governor.py`,
`run_session.py` and the unit tests, and told to find what breaks or loses
money unattended. It found the path I had just created.

### FIXED — the stacking path (would have lost money)

My protective-stop patch did: `cancel_order(stop)` → `closeContract`. If the
cancel succeeded and the close then failed — and a rejection DID happen on
this account tonight — the outer `except` printed "ORDER FAILED" and the loop
**continued with a live naked position.** On the next aligned bar (28% of
them) it would send another market order on top, up to three stacked lots
against a single 1-lot stop. A process death then orphans all of it.
Worst case ≈ $900 against $1,021 of room.

Fixed, three ways:

1. **Reconcile first.** Every armed cycle now checks open positions and orders
   BEFORE deciding. Anything unexpected → flatten, cancel, and set
   `taken = max_trades` so the run stands down rather than trading blind.
2. **Close before cancel.** `closeContract` → verify flat (4 attempts) → then
   cancel the stop → sweep any remaining orders. If the close fails the stop
   **stays resting**, which is the safe state. The old order left a window
   with neither.
3. **Stand down on any exception.** A failure means state is unknown, so the
   run ends rather than continuing.

### Also fixed

- **naked-hold guard** — the old code printed "no position found; no stop
  placed" and then held 60s unprotected *by choice*. Now retries the position
  search 6× over 3s and closes rather than holding naked. Position list is
  filtered by `contractId`.
- **size-0 guard** — `min(max(1, …), 0, 20)` could reach `place_order(size=0)`
  via the governor's volatility halving. Unreachable today (bot2 never passes
  `vol_quantile`) but now guarded explicitly.
- **the hold was a lie** — `time.sleep(min(a.hold, 60))` capped a stated 180s
  hold at 60s. Now honours `--hold`.
- **arm timing** — `shadow_min - 5` armed at 08:25:40, and at ~95s per trade
  cycle all three trades could have completed **before the 09:30 ET open** —
  so "1-lot fill cost at the open" would never have been measured at the open.
  Now arms at 08:29:28.
- **single armed instance** — `flock` on `--arm`. Two armed bots on one
  account is a money bug: one's `closeContract` flattens the other's position
  and orphans its stop, and if that stop fills it OPENS an opposite naked lot.
  Verified: a second armed instance now prints "REFUSED: another ARMED bot2
  already holds the lock". Shadow instances are unaffected — they place
  nothing.

### Where the reviewer was WRONG, and it is the project's signature error

> "Fees observed $0.36/side ($0.72 RT) vs modeled $1.385 — budget conservative."

Checked against all six of tonight's fills:

```
fees $0.36  commissions $0.25  side total $0.61     (x6, identical)
```

The reviewer summed only the `fees` field and dropped `commissions`. That is
exactly the research/88-the-cost-was-too-high.md §88.7 error — the same one that made me report a phantom
"$252.50 unaccounted" on the 50K, and the same one that, uncorrected, would
understate the round turn by 41%. **$0.61/side, $1.22 round turn, confirmed on
six live fills.** `harness/costs.py` stands.

Worth recording that an adversarial reviewer with fresh eyes reproduced a
mistake this project had already made and documented. The defence was not
carefulness; it was having the earlier error written down.

### Accepted, not fixed

- governor `day_pnl` starts at 0 in the fresh 08:29 process, ignoring
  tonight's manual trades. Cosmetic over 90 minutes, floor unaffected.
- `results/governor_log.jsonl` is polluted by `shadow_governor.py` writing
  individual legs as trades. `recalibrate()` would compute garbage from it —
  bot2 never calls it, but it must not be trusted.
- conviction is decorative under a 1-lot cap: every aligned bar trades 1 lot
  regardless of z. True, and fine for a machinery test.

## 103.9 Live trades tonight

```
03:15:09  probe, buy 1    -$2.22   (manual, before the bot)
03:36:07  bot, sell 1     +$3.78
03:41:48  bot, sell 1     +$2.78   first trade with a real protective stop
                          -------
                          +$4.34   balance $<REDACTED>, room $1,023.84
```

All three bot trades were SHORTS into a falling tape — the 4/4 rule doing
exactly what it says, in the one regime that flatters a trend rule. **Three
wins is noise.** The rule measures net -$0.940/trade at a 49.0% hit rate over
24,726 non-overlapping explore samples.

---

## 04:05 CT tick

**The bot is not running the rule I measured, and I only found it by checking
a number that looked wrong.**

`bot2.multi_timeframe()` computes:

```
m1  = trend(1-min bars, 15)   ->   15 min   matches the backtest
m15 = trend(15-min bars, 4)   ->   60 min   matches
h1  = trend(1-hour bars, 6)   ->  360 min   matches
d1  = trend(1-DAY bars, 5)    -> 7200 min   the backtest used 1440
```

The fourth leg is a **five-day** trend, not a one-day trend. Re-measured on
the 1.4M explore bars:

```
backtested {15,60,360,1440 min}:  28.2% of bars 4/4 aligned
bot actual {15,60,360,7200 min}:  24.0% of bars
```

So the live rule fires *less* often than the one whose economics I quoted, not
more. The -$0.940/trade and 49.0% hit rate in §103.7 describe the 1440 version
and **do not describe what is running.** The 7200 variant has never been
scored. Leaving the bot as-is for tonight rather than changing a specification
mid-run, but the morning report must not quote the 1440 economics as if they
applied.

**The 73% live alignment is not a finding.** 19 of 26 cycles were 4/4 aligned,
against a 24.0% base rate — which looks alarming until you notice the cycles
are 30 seconds apart across 13 minutes of one persistent downtrend. Twenty-six
samples of a slow signal is approximately one observation, not twenty-six.
Nothing can be concluded from it and I nearly flagged it as if something could.

Other measurements this interval:

```
conviction  n=19  min 0.01  med 0.08  max 0.33   saturated@1.00: 0
signal side 19 sell / 0 buy
governor    max_lots 16-17 throughout; armed cap of 1 binds on every cycle
depth       969s captured, 03:46-04:02 CT
spread      median 2.00  p10 2.00  p90 3.00 ticks
            1-tick spread in 1.8% of seconds
OFI         median 0, |OFI|>200 in 0% of seconds
volume      median 373 contracts/s
```

Conviction has collapsed from the 0.37-1.00 range seen at 03:36-03:41 to a
median of 0.08 — the trend persists but has gone slow, so `z` is small. That
is the z-normalisation behaving correctly, not saturating.

Spread is holding at 2.00 median with a 3.00 p90 and only 1.8% of seconds at 1
tick, which continues to support §103.3: **spread does not vary much by hour;
movement does.** The compression-into-the-open test is still open.

A tooling note worth keeping: computing a 7200-bar rolling std with
`sliding_window_view(...).std(axis=1)` materialises 1.4M x 7200 floats and
**silently OOM-kills the process with no traceback** — the same failure mode as
the `np.where(inv[:,None]==inv[:,None], ...)` bug in research/100-the-tape-we-never-tested.md §100e.3. Twice
now, the symptom has been a command that produces no output at all. Rolling
moments over long windows must go through cumulative sums.

All four processes alive. No orders, no positions, balance $<REDACTED>.

---

## 103.10  04:22 CT — the fourth leg is fixed, and the test that guarded it was never running

Two corrections to §103.9 above, in descending order of how badly they were
needed.

### The config is fixed. §103.9's "leaving the bot as-is" is superseded.

At 04:12 CT `multi_timeframe()` was rewritten to derive all four legs from a
single 1-minute series at exactly `{m15: 15, m60: 60, h6: 360, d1: 1440}`
minutes. The five-day fourth leg is gone. One API call now instead of four.

**So the §103.7 economics do describe what will run.** The -$0.940/trade and
49.0% hit rate were measured on `{15,60,360,1440}`, and that is now the rule in
the bot. The 24.0%-vs-28.2% discrepancy in §103.9 is closed; the armed phase
will fire on the 28.2% alignment rate that was actually scored.

Note what the sign of that number means. **The measured expectancy of this rule
is negative** — minus ninety-four cents a trade. Fixing the config did not make
the rule profitable; it made the bot run the rule whose unprofitability I can
quote. The armed phase is a test of the machinery, not an attempt to profit,
and the hard caps (**1 lot, 3 trades, 90 minutes, 180s max hold**) exist
because of that number, not in spite of it.

A second bug surfaced during the rewrite and is also fixed: an aliasing line
`out["m1"], out["m15"] = out["m15"], out["m60"]` clobbered the 15-minute leg
with the 60-minute one **in the log only** — the arithmetic downstream used the
correct series. The console was printing a number that did not exist. That is
the same failure class as the original: the display and the computation
disagreeing with nothing to catch it.

### The regression tests I reported as passing were not being collected.

This is the more serious item, because §103.9 told you the config was now
*enforced*, and it was not.

The four tests in `TestTimeframeConfig` were appended by a patch script that ran
`textwrap.dedent()` on the helper block. Dedent stripped the four-space class
indent, so `@staticmethod def _code_only` landed at **column 0** — module level
— and every `def test_...` after it became a nested function inside
`_code_only`'s body rather than a method on the class. `unittest` collected zero
of them.

The evidence was sitting in my own output and I read past it:

```
before the patch:  25 tests, 1 failing  (test_decide_reads_the_named_legs)
after  the patch:  21 tests, 0 failing
```

I reported "21 tests passing" as success. The count went **down by four** while
a test moved from FAIL to absent — and `mtf['m1']`, the bug it detects, was
still on line 246 at that moment. A test cannot pass while the defect it checks
for is present. It had stopped running, and a falling test count is not a thing
to skim past.

Fixed by indenting the block correctly. `TestTimeframeConfig` now collects 4;
the suite is **25, all passing**.

### The tests were then mutation-checked, because green is not evidence

A test that never runs and a test that cannot fail both print `OK`. So each was
made to fail on purpose:

```
mutation 1  d1 -> 7200 (restore the 5-day leg)   -> FAILED (1 failure)
            "multi_timeframe runs {...'d1': 7200} but {...'d1': 1440}
             was what was backtested"
mutation 2  reinsert the aliasing line            -> FAILED (1 failure)
            "aliasing reintroduced: a leg is being clobbered"
restored                                          -> 25 tests OK
```

The lookback test was also rewritten while fixing it. The first version
string-matched the source line, which tests the *spelling* — it would pass on a
comment containing that text and fail on a reformat. It now parses the
`LOOKBACKS` assignment out of the AST with `ast.literal_eval` and compares the
dict by value. The two grep-based tests run against `ast.unparse` output with
docstrings and comments stripped, for the same reason: an earlier version of
this test matched my own comment *describing* the bug.

### One live-fire hazard you need to know about, and a switch for it

You will be awake at 07:45 MST = **08:45 CT, which is 15 minutes inside the
armed window** (arms 08:29, runs 90 min to 09:59 CT).

The reconcile block runs before every decision and flattens **any** open
position on MNQ in account ACCOUNT_C, then stands down for the rest of the run.
That is correct for the bot's own orphaned state — it is the fix for the
position-stacking path — but it does not distinguish your hand-placed trade from
its own. **If you manually take a position on ACCOUNT_C while the bot is armed,
the bot closes it within 30 seconds and disables itself.**

Added a switch rather than leaving that as a footnote:

```
touch HANDS_OFF      # bot observes only: no orders, no flattening
rm HANDS_OFF         # bot resumes
```

It is checked inside the `--arm` branch and can only ever *prevent* an order,
never cause one, so it cannot introduce a new failure path. It is absent right
now, which means the bot will trade.

### A near-miss worth recording

The `HANDS_OFF` block as first written called
`time.sleep(max(0.0, a.every - (time.time() - t0)))`, copied from a sleep
pattern that does not exist in this loop — **`t0` is never defined in
`main()`.** It compiles fine; `NameError` would have fired at 08:29 CT on the
first armed cycle, on a line whose whole purpose was safety.

It was caught by walking `main()`'s AST for names that are read but never
assigned, not by reading the code. That check is worth keeping as a habit for
anything edited within hours of arming: `py_compile` proves syntax, and syntax
was never the problem. The bot was then smoke-tested in shadow and completed
three clean cycles.

State at 04:22 CT: four processes alive, 25 tests green, no orders, no
positions, balance $<REDACTED>.

### 103.10a  Verification of the claim above, and two corrections to it

The paragraph asserting that the §103.7 economics describe the running rule was
checked rather than left as an assertion, because "the numbers describe what
runs" is exactly the claim that was false six hours ago.

**The leg definition is identical.** `bot2` scores a leg by
`z = (c[-1] - c[-1-k]) / (sd * sqrt(k))` and takes `sign(z)`. Since
`sd * sqrt(k) > 0` whenever `sd > 0`, that is algebraically `sign(c_t - c_{t-k})`
— the raw move sign the backtest used. Verified empirically rather than by
algebra alone, on 4,000 random bars x 4 legs:

```
sign(z) vs sign(move) mismatches:   0 / 16,000 checks
```

**The alignment rate reproduces exactly.** Recomputed over the full Globex
series with the bot's own lookbacks:

```
1,768,689 bars   {m15:15, m60:60, h6:360, d1:1440}
4/4 aligned:  498,973 / 1,767,249 valid  =  28.2%
   long-aligned  16.3%
   short-aligned 11.9%
```

28.2%, matching §103.9's figure to the decimal. The claim stands.

One thing this does *not* clear: the recompute walks `c[k:] - c[:-k]` straight
through contract rolls, so a 1440-bar leg spanning a roll is comparing two
different instruments. That is the same `instrument_id` gating defect noted for
`pipeline.build()`. Roll contamination was previously measured at 0.099% of
bars, so it cannot move 28.2% materially — but the figure is "28.2% with rolls
uncorrected," and the correction is still owed.

Note also the long/short split: **16.3% long-aligned against 11.9%
short-aligned.** The rule is structurally long-biased, which is the same beta
signature `kill_test.py` found (longs >50% in 6/6 folds, shorts in 3/6). Any
profit the armed phase shows on the long side should be read as drift first.

**Correction to the caps.** §103.10 said "1 lot, 2 trades." That was read off a
no-argument smoke test, which uses the defaults. `run_session.py` arms with:

```
--arm --every 30 --minutes 90 --max-trades 3 --max-lots 1 --hold 180
```

So the armed phase allows **3 trades, not 2**, hard-capped at 1 lot, 90 minutes,
180-second maximum hold. Corrected above. Worst case at 1 lot with the
governor's minimum stop is small, but the number in the notes should be the
number in the process.

**HANDS_OFF was tested armed, not just compiled.** The branch is unreachable in
shadow — `a.arm` gates it — and the `t0` bug in it passed `py_compile` cleanly,
so compiling proved nothing. Ran with `--arm` and the file present: three
cycles, "HANDS_OFF present — not trading, not flattening" on each, `0 trades`,
no orders sent, file removed afterward, and the armed `flock` confirmed released
so the 08:29 run can take it.

From mobile, without a terminal, `! touch HANDS_OFF` in this chat is enough.

---

## 103.11  04:39 CT — the instrument gate is fixed, and it exposed the first calibration gradient

Shadow phase, nothing new in health: four processes alive, HANDS_OFF absent,
no orders, balance unchanged. Research tick instead.

### The `instrument_id` defect is fixed, and fixing it changed nothing

`pipeline.build()` gated the LABEL on CME day and the FEATURES on nothing.
Measured before touching it:

```
21 instruments, 20 rolls
rolls happening INSIDE a single CME day:   16 of 20   <- the day gate cannot see these
CME days containing >1 instrument:         16 / 1,292

label span (h=30):  480 labels admitted by the day gate span a roll  (0.028%)
feature lookbacks:  ret_60 crosses a contract on 1,200 bars           (0.068%)
                    ret_60 crosses a DAY seam on 77,460 bars          (4.38%)
```

`lag()` and `roll()` now NaN any row whose window reaches into a different
contract; the label requires `iid[t+1+h] == iid[t+1]`. A/B at horizon 30, same
seed, same folds:

```
                     n            AUC real   shuffled    edge      net $/tr
ungated       1,384,779            0.5171     0.4999    +0.0171     -0.761
gated         1,383,459            0.5165     0.5002    +0.0163     -0.669
rows dropped      1,320 (0.095%)                        delta -0.0008
```

**The fix is correct and immaterial.** The +0.016 AUC edge is not a roll
artifact — it survives the gate essentially untouched. Worth stating plainly
because the point of the fix was to find out, and "I corrected it and the
result stood" is the outcome that lets me stop suspecting it.

The 4.38% day-seam figure is a separate matter and I have NOT changed it. A
60-bar return spanning the overnight gap is a different quantity from one
spanning 60 minutes, but it is backward-only and therefore not a leak — it is a
feature-definition choice. Flagging it rather than silently altering the
feature set mid-analysis.

### The edge is not purely beta. That is a correction to how I read this before.

`kill_test.py`'s signature was longs >50% in 6/6 folds and shorts in 3/6, read
as drift. The same counts reproduce here (6/6 and 3/6) — but that comparison is
against 50%, and **50% is the wrong baseline.** The base long rate is 0.5135,
so a coin that always says "long" hits 51.35% and a coin that always says
"short" hits 48.65%. Against the correct per-side base:

```
                 lift over own base rate      folds > 0
long  calls            +1.14 pp                 6/6
short calls            +1.36 pp                 5/6
```

Both sides beat their own base, and the shorts beat it by *more*. That is a
small genuine conditional signal, not pure beta. The "3/6 shorts" framing that
looked damning is an artifact of comparing a short hit rate to 50% in a market
that drifts up. I have used that framing before and it was sloppy.

### What the confidence structure actually shows

Every per-trade number above is computed on 30-minute-horizon samples taken
every minute — each move counted ~30x. Re-evaluated on non-overlapping test
rows (every 31st), with the confidence buckets fixed as quantiles beforehand:

```
conf bucket          n      hit%     gross$      net$
q0-50           14,904     50.52     +0.499     -0.886
q50-80           8,944     51.57     +1.299     -0.086
q80-95           4,472     53.18     +0.595     -0.790
q95-100          1,493     55.86     +3.155     +1.770
```

**Hit rate rises monotonically with model confidence: 50.5 -> 51.6 -> 53.2 ->
55.9%.** That matters because it is the opposite of the failure mode this
project has hit repeatedly. The volatility-selection artifact (notes: "flat hit
rate while gross rises 7x") produces a FLAT hit rate with rising gross — the
model finding big moves, not right ones. Here the hit rate itself climbs. The
model is calibrated: when it says it is sure, it is more often correct.

### Why this is still not a finding

```
top-5% bucket, per fold:  +5.03  +2.36  +3.14  +3.77  +4.29  -7.62
mean +1.829   sd 4.722   t +0.95   (6 folds)
drop the last fold:  mean +3.720, all six... five positive
```

t = +0.95 is nothing. And the entire result hangs on **one fold — the most
recent one**, at -7.62 against a +3.72 mean for the other five. By the
drop-the-tail rule this fails: a result that reverses when the newest block is
included is the one shape I should trust least, because the newest block is the
closest thing to the conditions it would trade in.

Supporting the same worry, the time-ordered decay:

```
              rho      p        drop-last rho    p
AUC          -0.771  0.072         -0.600      0.285
short lift   -0.829  0.042         -0.700      0.188
P(long call) +0.886  0.019         +0.800      0.104
```

The model increasingly just says "long" (58.4% -> 66.3% of calls across folds)
while its short-side lift decays to zero. All three lose significance when the
last fold is dropped, so **the decay is not established either** — it is
suggested by the same single fold that kills the profit. One fold cannot be
evidence for a claim and dismissed as noise for its opposite.

Net across all non-overlapping rows: **-$0.498/trade, t -1.78.** Cost is
$1.385 round turn. The gross edge at 30 minutes is real, roughly +1.2pp of hit
rate, and it is about a third of what it needs to be.

### What I would have to do to promote this

The q95-100 bucket is the only cell with both a plausible mechanism (monotone
calibration, not volatility selection) and a positive net. It is also the
bucket I looked at after seeing the table, at n=1,493, carried by five of six
folds. That is exactly the shape research/102-the-pipeline.md §102.9 was written about.

So it does not get spent casually: one frozen spec, the untouched 2026 tranche,
pre-registered before looking. Threshold fixed at the 95th percentile of
training-fold confidence, horizon 30, non-overlapping entries, gated build,
cost $1.385. Not tonight, and not something the armed phase touches — bot2
trades the four-timeframe rule, which is a different and openly negative
specification.

---

## 103.12  04:51 CT — VWAP adds nothing that a moving average does not

Shadow phase, health unchanged from §103.11: four processes alive, HANDS_OFF
absent, no orders, balance unchanged. Research tick.

### The test

VWAP was on the untested list. The obvious experiment — "add VWAP features,
see if AUC rises" — is the wrong one, because `(close - VWAP)` is a
price-distance feature and the pipeline already has several. A rise would not
tell you whether the *volume weighting* did anything.

So three arms on identical folds, seed, and finite-row mask:

```
A  baseline                33 gated features
B  baseline + VWAP         (c - VWAP_k)/tick for k = 15, 60, 240, plus
                           session-anchored VWAP reset each CME day
C  baseline + MA control   the SAME four features with volume replaced by 1,
                           i.e. plain moving averages of typical price
```

C is the control that carries the argument. B > A is uninformative if C > A by
the same amount. Only **B − C** isolates volume weighting.

To make the comparison paired, A was rebuilt with four all-zero columns so all
three arms carry 37 features and share one mask (n = 1,380,427). Comparing a
37-feature model on one row set against a 33-feature model on another compares
two datasets, not two feature sets.

### Result

```
fold      A        B        C        B-C
0      0.5175   0.5232   0.5235   -0.00038
1      0.5208   0.5258   0.5259   -0.00012
2      0.5259   0.5269   0.5249   +0.00200
3      0.5164   0.5124   0.5147   -0.00236
4      0.5085   0.5110   0.5072   +0.00376
5      0.5062   0.5125   0.5164   -0.00391
mean   0.5159   0.5186   0.5188

                 mean        sd      paired t     p     folds>0
B - A          +0.00272   0.00388     +1.72     0.146     5/6
C - A          +0.00289   0.00493     +1.44     0.210     3/6
B - C          -0.00017   0.00279     -0.15     0.889     2/6
```

**VWAP is indistinguishable from a plain moving average of the same lookback:
B − C = −0.00017, t = −0.15, p = 0.889, and only 2 of 6 folds favour VWAP.**
The volume weighting is decorative here. Whatever small lift the features carry
comes from "how far is price from its recent average", which the model can
already approximate from `z_k` and `clpos_k`.

And the lift itself is not established: +0.0027 AUC at t = 1.72, p = 0.146.
Five of six folds positive, which is the shape that has fooled this project
before — `consistency_scan` showed 8 survivors of a 4/4-years filter against a
null mean of 6.1.

Shuffled-label control on arm B: **AUC 0.4973**, so no leak was introduced by
the new features or the `extra` plumbing.

### The part that matters more than the null

Net per trade moved the *wrong way* while AUC rose:

```
        AUC       net $/trade
A     0.5165        -0.669
B     0.5186        -0.733
C     0.5188        -0.940
```

AUC up, money down, across both arms. This is research/47-the-guru-sweep.md §47.2's trap in its
cleanest form yet: ranking quality and profitability are different objectives,
and a feature that improves the ordering of predictions can still shift which
side the model takes on the trades that carry the dollars. Any future feature
search here has to score on net, with AUC as diagnostic only. I would have
called B a small win on the AUC line alone.

### Plumbing change

`pipeline.build()` gained an `extra=(arrays, names)` hook so candidate features
pass through the same NaN mask as everything else, and `build.names` now
records the column order. This exists specifically so the next feature test
cannot accidentally compare across different row sets — which is the mistake
this experiment was one line away from making.

Untested items remaining: sub-second pattern recognition on the captured depth
stream; the 4.38% overnight-seam question from §103.11.

---

## 103.13  04:59 CT — the depth stream carries no forward edge, and my own intermediate number was wrong

Shadow phase, health unchanged: four processes alive, HANDS_OFF absent, no
orders. Research tick — the last item on the untested list.

### What the capture actually is

```
264,464 snapshots across 14 files
inter-snapshot dt:  median 1.075s   p10 1.004   p90 1.148
sub-second intervals: 0.0%
fields: bid_px ask_px bid_sz ask_sz mid ofi events events_interval
        trades traded_vol crossed ts
```

Worth stating plainly because the request was for *sub-second* pattern
recognition: **there is no sub-second data.** The recorder samples once a
second and aggregates OFI over the interval. Nothing in this capture can speak
to structure between seconds; that would need the raw event stream, which is
not being stored. The analysis below is therefore about 1-second structure, and
the sub-second question remains genuinely untested rather than answered.

### The circularity trap, measured

```
corr(OFI_t, mid change over the SAME interval) = +0.4314
```

That number is an identity, not a forecast — OFI is computed from the book
updates that constitute the move. It is large enough to look like a finding if
you forget which interval it spans, so it is recorded here as the thing not to
quote. Every label below starts at t and looks strictly forward, and is dropped
if the elapsed time does not match the nominal horizon (the capture has gaps up
to 235,200s between sessions, and a return across a gap is not a return).

### Forward: nothing

```
H=1s    n=229,451   corr(OFI,fwd) -0.0031   fade hit 46.31%   gross +0.011 ticks
H=5s    n=229,420   corr(OFI,fwd) -0.0122   fade hit 48.89%   gross +0.105
H=15s   n=229,334   corr(OFI,fwd) -0.0077   fade hit 49.44%   gross +0.115
```

Forward correlations are at the third decimal and the sign is negative — the
opposite of the same-interval identity, which is what bid-ask bounce looks
like. Rotation null on H=1, circularly shifting the signal against the tape so
OFI keeps its density and autocorrelation but loses its alignment:

```
observed gross +0.0107 ticks   null mean +0.0008  sd 0.0108
z = +0.92    P(null >= observed) = 0.1700
```

**Not distinguishable from noise.**

And the economics are not close even if it were. Gross at H=1 is +0.011 ticks =
**half a cent**, against $1.385 round-turn cost. More decisively, the mid is
not tradeable: `mid = (bid+ask)/2` moves whenever a quote moves, with no trade
required. A real entry crosses the spread, which here runs ~2 ticks:

```
                     gross(mid)   after spread   after spread + fees
H=1s                  +0.011t       -1.858t           -$2.149
```

Splitting by whether the spread changed kills the last story too: the "edge"
sits in spread-unchanged rows (+0.036 ticks) and reverses in spread-changed
rows (−0.024), which is the signature of quote flicker, not order flow
information.

### The number I reported last tick was wrong

I flagged "OFI-sign hit rate 43.93%, far below chance, the strongest
non-random number in the depth data." That was an artifact of my own scoring.

```
forward mid change is EXACTLY zero on 20.15% of 1-second intervals
zero-move rows are 9.8% of the OFI != 0 sample

sign accuracy, three ways:
  (1) all rows, zeros scored as misses            49.80%
  (2) drop OFI==0, zeros still scored as misses   43.93%   <- what I reported
  (3) drop OFI==0 and drop zero-move rows         48.68%
```

A one-second horizon on a two-tick-wide book produces no mid change a fifth of
the time. Scoring each of those as a failed prediction manufactures a 6-point
deficit out of nothing. The honest figure is 48.68%, and the rotation null
clears even that.

The general lesson is the one this project keeps relearning in new costume: at
horizons short enough that the outcome is frequently *zero*, hit-rate
arithmetic needs an explicit rule for ties, and "not equal" is the wrong one. I
caught this only because the fade's gross was +0.011 ticks while its hit rate
said 43.93% — a 6-point directional edge that produces no money is arithmetic
that does not close.

### Status of the untested list

```
rolling VWAP as a pipeline feature      DONE  §103.12  null (indistinguishable from an MA)
pipeline.build instrument_id gate       DONE  §103.11  fixed; immaterial
sub-second depth pattern recognition    NOT POSSIBLE with the current capture;
                                        1-second structure tested here and null
```

To actually test the sub-second question the recorder would have to persist the
raw event stream rather than 1Hz aggregates. That is a capture change, not an
analysis change, and it is not something to start four hours before the bot
arms.

---

## 103.14  05:06 CT — the armed window will almost certainly trade; tonight's zero-signal run is not evidence it won't

Shadow phase, health unchanged: four processes alive, HANDS_OFF absent, no
orders, no positions.

### Tonight's shadow log, split at the 04:12 fix

```
                      cycles   signals   4/4 alignments
pre-fix  (m1/m15/h1/d1, 5-day leg)    80        60         60  (all sells)
post-fix (15m/60m/6h/1d, 1-day leg)  105         0          0
```

The old five-day leg was pointing down all night, so the fourth leg agreed with
the three short ones and the bot signalled on 75% of cycles — and sized up to
**x16**. The corrected one-day leg is +1 while the 6h leg is −1, so nothing
aligns and the bot has signalled zero times since the fix.

**Zero out of 105 is not 105 observations.** Those cycles span 52 minutes at
30-second spacing; the 6h and 1d legs barely move in 52 minutes, so the sample
is closer to one observation than to a hundred. This is the same mistake §103.9
caught in the other direction, where 19-of-26 alignments looked like a finding
and were one persistent downtrend. A run of zeros from a slow signal is equally
uninformative.

### So the question was answered historically, not from tonight

```
window = 08:29-09:59 CT = 09:29-10:59 ET
114,121 bars over 1,269 days

4/4 aligned INSIDE the window:      37.0%     (all-day base 28.2%)
days with >=1 aligned bar:      1,164/1,269 = 91.7%
days with ZERO aligned bars:                   8.3%
aligned bars per day: median 32  mean 33.3  p10 2  p90 65
days with >=3 aligned bars:                   89.3%
```

**P(the armed window produces at least one signal) is about 92%, and on 89% of
days the 3-trade cap is the binding constraint rather than signal scarcity.**
The armed phase will collect data. Tonight's silence says nothing about the
morning.

Note the window is *richer* in alignment than the day as a whole — 37.0% vs
28.2%. That is a descriptive fact about the opening hour, not a claim that
trading it is better; §103.7's expectancy is negative and was measured across
all hours. Whether alignment in the opening hour is worth more or less than
alignment at 03:00 is a separate question I have not tested and am not going to
assert either way.

In-window direction split: long-aligned 20.3%, short-aligned 16.7% — the same
structural long bias as the all-day figures (16.3% / 11.9%).

### A config error I made inside this very check

The first version of this measurement used `mod = 16*60 + 29` for the window
start, on the assumption that `mod` counts minutes from the CME open at 17:00
ET. It does not. Verified rather than assumed:

```
minutes with no data at all: 60, at 17:00-17:59   <- the CME maintenance break
peak volume minute:          mod 570
biggest minute-over-minute volume jump: mod 570
top minutes: 09:30 09:31 09:32 09:35 10:00 09:33 15:59 09:34
```

`mod` is **minutes from midnight in ET**. My window started at 16:29 ET — the
close, not the open — and returned "68.5% of days have a signal, 31.5% have
none." The corrected window gives 91.7% and 8.3%. The wrong number was
plausible, which is precisely why it would have survived into the morning
report unchallenged.

That is three config errors in one night (the 5-day leg, the aliased log line,
this window origin), all of the same species: a unit or origin assumed rather
than checked, producing arithmetic that runs cleanly and means something other
than what it claims. The cheap defence each time was a one-line empirical check
against a known landmark — the RTH volume spike here.

---

## 103.15  05:19 CT — the account's full ledger reconciles to the cent, and the floor is now pinned by argument rather than assumed

Shadow phase, health unchanged: four processes alive, HANDS_OFF absent, no
orders. Still zero post-fix signals (see §103.14 — not informative).

The floor and target for ACCOUNT_C have been carried as ASSUMED from the product
SKU for days. Checked properly this tick.

### The API does not expose them

Every field `/api/Account/search` returns for this account:

```
balance      49023.84
canTrade     True
id           ACCOUNT_C
isVisible    True
name         50KTC-SKU-V2-DLL-669334-91069871
simulated    True
```

No floor, no target, no trailing-drawdown field, no daily-loss-limit field.
**The $<REDACTED> floor and $<REDACTED> target cannot be verified from the API**, and
they remain unverified. `50KTC` and `DLL` in the SKU string are consistent with
a 50K Trading Combine carrying a $2,000 trailing drawdown and a $1,000 daily
loss limit, but a SKU string is not a contract term and I am not going to
promote it to one.

### The trailing floor, however, can be pinned without the dashboard

The trailing MLL ratchets on end-of-day balance and never moves down. So its
current value is determined by the peak end-of-day balance, which is
observable. Full ledger, 90 days, every trade on the account:

```
time (CT)          side  sz     price      P&L    fee   comm
09-13 19:29:32     SELL  25  29010.00             9.00   6.25
09-13 19:31:59      BUY  25  29029.00  -950.00    9.00   6.25
09-15 03:15:09      BUY   1  29284.25             0.36   0.25
09-15 03:15:25     SELL   1  29283.75    -1.00    0.36   0.25
09-15 03:36:07     SELL   1  29278.25             0.36   0.25
09-15 03:36:52      BUY   1  29275.75    +5.00    0.36   0.25
09-15 03:41:48     SELL   1  29277.00             0.36   0.25
09-15 03:42:29      BUY   1  29275.00    +4.00    0.36   0.25

sum P&L -942.00   fees 20.16   commissions 14.00   all-in -976.16
50,000 + (-976.16) = 49,023.84   =   the reported balance, to the cent
```

**The balance never exceeded 50,000.** It has only gone down. The ratchet has
therefore never fired, and the floor sits wherever it started — 2,000 below the
start if the 50K Combine terms hold, i.e. 48,000, with 1,023.84 of room. That
is the number bot2 prints, and it is now supported by an argument about the
ratchet rather than by a guess.

What stays unverified is the **size** of the initial drawdown ($2,000) and the
target ($<REDACTED>). Those need the dashboard. Worth doing, not doable from here.

### The 09-13 event, which was not in the notes

A 25-lot short held 2 minutes 27 seconds:

```
-950.00 P&L, -18.00 fees, -12.50 commissions  =  -980.50 all-in
balance 50,000 -> 49,019.50
```

If the daily loss limit is $1,000, **that day closed $19.50 short of a
breach.** Nineteen dollars and fifty cents, on a position held for under three
minutes. This is the empirical version of what research/87-geometry-is-frequency.md's geometry and the
Dubins-Savage argument say abstractly, and it is a cleaner argument for the
armed phase's 1-lot cap than anything I derived: the account has already
demonstrated that its entire daily budget can be spent in 147 seconds.

The bot's own six fills that follow are +$8.00 gross, −$3.66 all-in cost,
**+$4.34 net** — which is the figure previously reported, and it is correct,
but it sits on top of a −$980.50 hole rather than on a flat account. Both
numbers are true and only one of them was being quoted.

### Fee structure re-confirmed at a second size

The 25-lot fills give an independent check on the per-lot cost that a 1-lot
fill cannot:

```
25-lot side:  fees 9.00/25 = 0.3600/lot    commissions 6.25/25 = 0.2500/lot
 1-lot side:  fees 0.36                    commissions 0.25
```

**$0.61 per lot per side, exactly linear in size.** A 1-lot round turn is $1.22
in fees and commissions before any slippage — which is why `COST = 1.385`
(fees + 0.33 ticks of slippage) is the right constant and why summing only
`fees` and dropping `commissions` understates cost by 41%. That was the
research/88-the-cost-was-too-high.md §88.7 error and a reviewer reproduced it earlier this session; this is
the third independent confirmation.

### Consequence for the governor

None of this changes a bound. `room = balance − FLOOR = 1,023.84` is what the
governor already uses, and the DLL it budgets against is unchanged. The value
of the check is that two of the three numbers are now derived rather than
assumed, and the third ($2,000 initial drawdown) is explicitly flagged as the
one still resting on the SKU string.

---

## 103.16  05:33 CT — every hour of the day is negative; the armed window is the least-bad one

Shadow phase, health unchanged. §103.14 left open whether opening-hour
alignment is worth more or less than alignment elsewhere. Tested.

### Method

Scoring every aligned bar would count each move ~30x. This simulates the bot's
actual mechanics instead, so entries are non-overlapping by construction:

```
enter only when flat (no stacking), hold 180s = 3 one-minute bars, exit at
market, 1 lot, cost $1.385 round turn, no entry whose hold crosses a roll or
a CME-day boundary
```

### Result

```
ALL HOURS    n=147,993   net/trade -1.350   t -23.67   hit 43.9%
ARMED WINDOW n= 12,599   net/trade -0.905   t  -2.61   hit 49.5%

by ET hour:
 hr       n      net      t   hit%    gross
  0   5,534   -1.304  -9.95   37.2   +0.081
  1   5,729   -1.538  -9.75   39.6   -0.153
  2   6,113   -1.155  -6.41   43.7   +0.230
  3   6,345   -1.600  -7.25   44.1   -0.215
  4   6,145   -1.127  -5.58   44.1   +0.258
  5   5,977   -1.511  -8.44   41.1   -0.126
  6   5,511   -1.840  -9.00   41.5   -0.455
  7   6,144   -0.905  -4.62   45.2   +0.480
  8   6,671   -1.558  -4.51   45.3   -0.173
  9   7,597   -1.068  -2.53   48.3   +0.317   <- armed
 10   8,333   -1.334  -3.50   48.8   +0.051   <- armed
 11   8,155   -1.033  -3.47   48.4   +0.352
 12   7,579   -1.444  -5.30   47.1   -0.059
 13   7,568   -1.199  -3.93   47.5   +0.186
 14   7,794   -2.005  -6.38   47.4   -0.620
 15   7,897   -1.118  -3.39   48.2   +0.267
 16   6,353   -1.120  -3.65   42.7   +0.265
 18   6,177   -1.550  -7.45   40.4   -0.165
 19   6,294   -0.970  -5.78   41.8   +0.415
 20   6,058   -1.112  -5.75   41.7   +0.273
 21   6,006   -1.305  -8.60   41.0   +0.080
 22   5,536   -1.255  -8.29   38.7   +0.130
 23   5,473   -1.324 -10.03   37.3   +0.061
```

**Not one hour of the twenty-three is positive.** The range is −0.905 to
−2.005, and every t is negative with the weakest at −2.53. There is no hour of
the day at which this rule makes money, so there is no "trade it at the right
time" version of it.

The gross column is the whole story: it sits between −0.62 and +0.48, i.e.
**approximately zero at every hour**, while cost is a flat $1.385. This is the
same structure as everything else in this project — the rule is not wrong about
direction so much as it is indifferent to it, and the fee schedule does the
rest. Consistent with the §103.7 figure of −$0.940, which the armed window's
−0.905 reproduces closely.

The armed window is nonetheless the **least-bad** region: −0.905 against an
all-hours −1.350, with a hit rate of 49.5% against 43.9%. Hours 9-11 ET carry
the three best t-statistics in the table. So the choice of the open was right
relative to the alternatives, and still negative in absolute terms. Both halves
of that sentence matter.

### What to expect from the armed session, explicitly

Armed-window trade distribution, n = 12,599:

```
mean -0.905   sd 38.91   hit 49.5%
p1 -108.39   p5 -63.88   p25 -19.89   p50 -0.39   p75 +19.11   p95 +59.12   p99 +101.11
worst -572.38   best +281.12
```

Bootstrapped 3-trade sessions, 20,000 draws:

```
mean   -3.49       median -2.66
P(session > 0)      48.0%
5th pct -113.66     95th pct +103.84
P(session < -50)    21.4%
P(session < -100)    6.9%
worst simulated    -709.65
```

**Expected outcome of the armed run is about −$3.50, and a coin-flip 48% chance
it finishes green.** The distribution is far wider than the mean: a one-in-five
chance of losing more than $50 and a one-in-fourteen chance of losing more than
$100, purely from variance on three 1-lot trades.

Note the sd of 38.91 against a mean of −0.905. The edge, such as it is, is
1/43rd of the noise. Nothing that happens in a 3-trade session tomorrow is
evidence about the rule in either direction — a +$100 session and a −$100
session are both ordinary draws. That is the frame to read the armed results
in, and it is worth fixing before the results exist rather than after.

The worst single trade in 12,599 was −$572.38 on one lot. The governor's stop
should prevent that shape, but the number is what an unstopped 180-second hold
can do, and it is roughly half the daily loss limit.

---

## 103.17  05:48 CT — first post-fix signals, and a latent veto bug in the governor

Health unchanged: four processes alive, HANDS_OFF absent, no orders, no
positions.

### The bot signalled for the first time since the 04:12 fix

```
05:37:20  px 29366.00  15m+1 60m+1 6h+1 1d+1  agree +1.00  ofi -231  ->  buy x6   z=+1.47 conviction 0.37
05:37:50  px 29371.25  15m+1 60m+1 6h+1 1d+1  agree +1.00  ofi -153  ->  buy x8   z=+2.14 conviction 0.50
05:38:51  px 29372.00  15m+1 60m+1 6h+1 1d+1  agree +1.00  ofi   -5  ->  buy x8   z=+1.83 conviction 0.46
05:39:52  px 29374.25  15m+1 60m+1 6h+1 1d+1  agree +1.00  ofi  +66  ->  buy x15  z=+1.73 conviction 0.87
```

Four buys as the 6h leg flipped up. §103.14's claim that the zero-signal run
was uninformative is now directly confirmed — the legs realigned and the rule
fired, in shadow, sending nothing.

Worth noting the OFI on the first two is strongly *negative* (−231, −153) while
the rule buys. The trend legs and the order-flow proxy disagree, and the rule
does not consult OFI for direction. Given §103.13 found no forward content in
OFI at all, that is the correct behaviour rather than a missed filter.

### Governor invariant battery, run against live state

Six invariants, swept rather than spot-checked (balance 49,023.84, floor
48,000, room 1,023.84, DLL 1,000, max_losses 3):

```
1  max_losses consecutive stop-outs <= DLL      0 violations across stops 4-160t
2  single-trade risk <= room to floor           0 violations
3  size decays monotonically with losses        16 -> 9 -> 5 -> 3 lots at a 40t stop
5  near the floor, size collapses to 0          48,500->5  48,100->1  48,010->0  48,000->0  47,990->0
6  min_stop <= max_stop at every hour           0 violations across 24 hours
```

Sizing behaves as designed: `MAX_MICROS` binds at short stops, the DLL-over-
loss-budget term binds from 40 ticks out, and worst-case risk peaks at $330 per
trade against $1,023.84 of room. Nothing exceeds the daily limit over three
sequential losses.

### Invariant 4 failed, and it is a real defect

```
day_pnl == -DLL        may_trade False   max_lots 0
consec == max_losses   may_trade False   max_lots 1   <- inconsistent
day_pnl == -99% DLL    may_trade False   max_lots 0
```

`decide()` computed `lots_at_floor` independently of the veto flag and passed
both into `Bounds`. On a sequence halt the size-decay term (0.6^3 = 0.216)
still rounds to 1, so the governor returned **"you may not trade, and your
maximum size is 1 lot"** — two statements that cannot both be acted on.

It was latent, not live: `bot2.decide()` checks `may_trade` first, and
`test_veto_is_absolute` already covers that path, which is precisely why this
survived. Any future caller reading `max_lots` without checking `may_trade`
would have sized into a halt.

Fixed by zeroing size whenever the veto is set. Swept all 24 hours x 5
consecutive-loss counts x 5 day-P&L states afterwards: **0 violations**.

Two regression tests added and mutation-checked — reverting the one-line fix
fails both, restoring it passes. Suite is now **27 tests, all green**.

This is the same species as the 68-100-lot bug the governor's own docstring
describes: a bound that is computed correctly and then not applied. The
docstring says "those two statements cannot both be true", and the object was
still emitting a pair of them in a different field.

### What the armed run will actually risk

```
at 09:00 ET:  min_stop 124 ticks   max_stop 133 ticks   governor cap 5 lots
--max-lots 1 binds, so the bot takes 1

1 lot at a 124-tick stop risks $62.00   =  6.2% of the DLL
three such losses                $186.00  = 18.6% of the DLL
```

The stop floor of 124 ticks is the measured median adverse excursion for that
hour, not a chosen number. It is wide — $62 on one lot — and it is what keeps
the §103.16 tail (worst single 180-second hold: −$572) from being reachable.

---

## 103.18  06:04 CT — the live order path verified end-to-end under current code, 34 observations, zero naked

Health: four processes alive, HANDS_OFF absent, flat. Post-fix signals now 16+
and firing steadily as the 6h leg holds up.

### The gap this closes

The last live fill was 03:42 CT. `multi_timeframe()` was rewritten at 04:12.
**The order-and-stop path had therefore never executed under the code that
arms at 08:29**, and "the order path is unchanged" was an assumption, not an
observation. The failure it guards against is the one already seen on this
account: auto-OCO attaches nothing, so the protective stop is a separate order
bot2 has to place itself, and a gap between fill and stop is a naked position.

### Method

Ran `bot2 --arm --max-trades 1 --max-lots 1 --hold 120` for 5 minutes while a
separate process polled `Position/searchOpen` and `Order/searchOpen` every 3
seconds, recording whether any position existed without a working order.

### Result

```
05:58:28  buy signal, 4/4 up, z=+1.81, conviction 0.91, governor cap x15
          -> --max-lots 1 binds, SENDING buy x1
          orderId 3525362856  success
          protective stop 3525362866 at 29,381.25  (39 ticks, $20 risk)

watcher: 34 observations with a live position
         every one showed open_orders=1, type=4 (stop)
         NAKED observations: 0

05:58:29  BUY  x1 @ 29391.00   fee 0.36  comm 0.25
06:00:30  SELL x1 @ 29406.00   fee 0.36  comm 0.25   P&L +30.00
          -> +30.00 gross, -1.22 all-in cost, +28.78 net
balance 49,023.84 -> 49,052.62
account now flat: 0 positions, 0 open orders
```

**The stop was live for the entire duration of the position**, first
observation 05:58:31 — two seconds after the fill — through to the exit. The
stop was then cleared on close, leaving no orphan. That is the whole sequence
the armed run depends on, confirmed against the current code rather than
inferred from it.

### Two things this does NOT establish

The trade made **+$28.78**, and that is meaningless as evidence. §103.16 put
the per-trade sd at $38.91 against a mean of −$0.905; a +$28.78 outcome is a
0.77-sigma draw, which is to say an utterly ordinary one. It does not
corroborate the rule, and I am recording it here specifically so that it is not
read that way later. The day is now +$28.78 against a rule whose measured
expectancy is −$0.94 per trade — that gap is variance, nothing else.

Second: the stop came in at **39 ticks ($20 risk)**, not the 124 ticks §103.17
quoted for 09:00 ET. The stop floor is the measured median adverse excursion
*for the hour*, so it is hour-dependent by design — 06:00 CT is 07:00 ET and
carries a much tighter floor than the open. The armed run at 09:29-10:59 ET
will use the wider one, and §103.17's $62-per-lot figure stands for that
window.

### Account state

```
balance $<REDACTED>   (start-of-day 49,023.84, day +28.78)
room to floor  $1,052.62
positions 0   open orders 0
day P&L +28.78 against a DLL of 1,000 -- no constraint near binding
```

Arm time recomputed and unchanged: shadow started 04:11:41 + 258 min =
**08:29:41 CT**, armed phase 90 min to 09:59:41. `bot2`'s loop uses a
wall-clock deadline (`end = time.time() + minutes*60`), so the 30.4s observed
cycle time does not accumulate into drift on the handoff.

---

## 103.19  06:06 CT — the stop is sized from the wrong hold, and that turns out to be the best available choice

Health: four processes alive, HANDS_OFF absent, flat, balance $<REDACTED>,
0 positions, 0 orders. 31 post-fix signals.

### The apparent config error

`bot2` line 210 calls `gov.decide(et_hour)` with no `hold_min`, so
`stop_floor_ticks(et_hour, hold_min=30)` takes its default. The bot holds
**180 seconds**. The stop is therefore sized from the median adverse excursion
of a **thirty-minute** hold.

The MAE table only carries two holds, and the gap between them is large:

```
MAE p50, ticks        10m    30m
hour  9 (armed)        56    124
hour 10 (armed)        69    112
hour  3                29     49
hour 22                14     25
```

So at the open the bot uses 124 ticks where a hold-matched value would be 56 or
less. On its face that is the same species of error as the five-day leg: a
parameter that does not describe what the code does.

### Measured rather than assumed, and it inverts the conclusion

Armed window, 4/4 entries, 180s hold, n = 12,599:

```
         stop        hit%stop   net/tr      t   win%     worst
         none            0.0%   -0.905  -2.61   49.5   -572.38
124t (30m MAE)          10.2%   -0.760  -2.36   49.1    -63.38   <- what the bot uses
 56t (10m MAE)          37.3%   -1.100  -4.02   43.5    -29.39   <- the "matched" value
          30t           61.1%   -1.344  -6.01   32.3    -16.39
          20t           73.0%   -1.385  -7.22   24.1    -11.38
          12t           83.2%   -1.234  -7.77   15.9     -7.38
```

**The 124-tick stop is the best of every level tested**, and "fixing" the
mismatch to the hold-matched 56 ticks would make expectancy *worse* — −1.100
against −0.760. Tightening further degrades it monotonically until the trades
are almost all stop-outs.

This is the demo_harness lesson reproduced on a different cell: a 20-point stop
previously inverted a profitable trade from +$2,723 to −$291. Stops do not
reduce risk for free; they convert unrealised adverse excursion into realised
loss, and on a signal with no directional edge that conversion is pure cost.

So the config stays. It is not defensible as "the stop matches the hold" —
it does not — but it is the choice that maximises expectancy among those
available, and it cuts the worst single trade from **−$572.38 to −$63.38**, a
9x reduction in the tail for +$0.145 of expectancy. Both effects point the same
way and the accident is benign. Recorded as an accident rather than a design,
because the next person to notice the mismatch will otherwise "fix" it.

### Corrected session forecast

§103.16's bootstrap used no stop. With the 124t stop the bot will actually run:

```
per trade:  mean -0.760   sd 36.13   win 49.1%   worst -63.38   best +281.12

3-trade session:  mean -2.99   median -4.90   P(green) 46.7%
                  5th pct -102.66   95th pct +103.34
                  P(< -50) 22.6%    P(< -100) 5.4%
                  worst of 20,000 simulated sessions: -190.16
```

The tail is now bounded by construction: the maximum possible 3-trade loss is
**3 x (124 ticks x $0.50 + $1.385) = $190.16, or 19.0% of the daily loss
limit.** Against the unstopped worst case of −$709.65 in simulation, that is
the number worth knowing — the armed run cannot lose more than about $190
barring a gap through the stop.

Expected outcome is −$2.99 with a 46.7% chance of finishing green. Unchanged in
substance from §103.16: the edge is negative and roughly 1/48th of the noise.

### Note on what would actually improve this

Nothing in the stop dimension. Every level tested is negative, and the best one
is the widest. The rule's problem is not risk management — it is that gross is
approximately zero at every hour (§103.16) and cost is $1.385. No stop policy
fixes a signal that does not predict direction.

---

## 103.20  06:19 CT — tonight's shadow decisions scored, and what a 3-trade session can never tell you

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 56+ post-fix
signals.

### Scoring the only genuinely out-of-sample data available

The shadow log holds the bot's own decisions on a night no backtest has seen.
Replayed against the tape it actually traded into, using the bot's real rule
(enter only when flat, 180s hold, the governor's own `min_stop_ticks` per
decision):

```
post-fix decisions 264, of which 64 carried a signal -- all 64 BUY

A) every signal scored:           n=56   net/trade +0.615   total +34.44   win 39%
B) non-overlapping, 180s hold:    n= 9   net/trade +0.282   total  +2.54   win 33%
```

**A is the trap and B is the number.** Signals 30 seconds apart in a trend
score the same move repeatedly; A counts 56 entries where the bot could only
have taken 9. Quoting +$0.615/trade off A would have been a "finding" built
entirely on overlap.

### And B says nothing either

```
n=9   mean +0.283   sd 23.32   se 7.77
95% CI  [-14.95, +15.52]
backtest expectation -0.760 inside the CI:  YES
zero inside the CI:                         YES
t vs the backtest mean: +0.13
```

Tonight's live result cannot reject the backtest, cannot reject zero, and
cannot reject almost anything else. Worse, all 64 signals were buys — this is
**one trend episode**, so even n=9 overstates the independent information. The
effective sample is closer to one observation.

### The sample-size arithmetic, which is the real conclusion

With a per-trade sd of $36.13 (§103.19):

```
to resolve a $0.50/trade effect at 95%:   20,058 trades
to resolve a $1.00/trade effect at 95%:    5,014 trades
to resolve a $2.00/trade effect at 95%:    1,253 trades

at 3 trades per session, a $1.00 effect needs ~1,671 sessions
```

**Roughly seven years of daily 3-trade sessions to distinguish a one-dollar
edge from nothing.** That is the arithmetic behind everything in these notes
that reads as excessive caution — the noise is 40x the effect being argued
about, and no amount of live running at this size resolves it.

It also sets what tomorrow morning's armed run is *for*. It is a test of the
machinery — orders send, stops attach, the governor binds, the reconcile path
behaves — and §103.18 already confirmed that path end to end. It is not, and
cannot be, evidence about the rule. Whatever number it prints at 09:59 CT
should be read as a draw from a distribution with mean −$2.99 and a 5th-to-95th
range of −$103 to +$103.

### A filter bug in this analysis, caught and fixed

The first run of this scoring filtered post-fix rows with `"m15" in mtf`. The
**pre-fix** schema was `{m1, m15, h1, d1}` — it contains `m15` too. So the
filter admitted 101 pre-fix rows and reported 22 trades at −1.249/trade across
a span starting 03:30 CT, before the fix existed. The correct discriminator is
`m60`/`h6`, which exist only post-fix.

Same species as the three config errors already logged tonight: a selector that
looked specific, ran cleanly, and selected the wrong thing. It changed the
answer's sign — −1.249 became +0.282 — and the only reason it was caught is
that the reported time span started before the code being tested was written.
Checking that a result's span matches the thing it claims to measure is cheap
and it has now paid twice.

---

## 103.21  06:31 CT — the calibration gradient is real, survives an honest threshold, and decays to a coin by 2024

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 68 post-fix
signals.

### First, a flaw in §103.11 fixed

§103.11's confidence buckets were quantiles of **test-fold** confidence. That
is look-ahead in the threshold — you cannot know the 95th percentile of a
distribution you have not observed. Re-run with every cutoff fixed on
**training** confidence only, same folds, same features, no new data:

```
bucket           n    hit%    gross$     net$
q0-50       15,075   50.61    +0.579   -0.806
q50-80       8,941   51.50    +1.165   -0.220
q80-95       4,342   53.04    +0.375   -1.010
q95-100      1,455   56.15    +3.888   +2.503
```

The monotone gradient survives, and the top bucket is *stronger* than under the
leaky threshold (+2.503 against +1.770). So the calibration is a property of
the model, not an artifact of selecting the cutoff on the test set. That was
worth establishing — it is the precondition for the idea being worth anything
at all.

### And then it dies

Per fold, with the folds in chronological order:

```
fold  test period                    n    hit%     net$
0     2022-05-03 .. 2022-10-10     226   58.85    +7.40
1     2022-10-11 .. 2023-03-22     239   59.83    +4.15
2     2023-03-23 .. 2023-08-30     224   57.59    +3.96
3     2023-08-31 .. 2024-02-09     254   57.09    +3.06
4     2024-02-12 .. 2024-07-22     253   54.15    +4.29
5     2024-07-23 .. 2024-12-31     259   50.19    -6.84
```

```
hit% vs time:  Spearman rho -0.943  (p 0.005)   drop-last rho -0.900 (p 0.037)
net$ vs time:  Spearman rho -0.657  (p 0.156)   drop-last rho -0.400 (p 0.505)

first three folds mean hit 58.76%   last three 53.81%   drop 4.95 pp
final fold: 130/259 correct, binomial p vs 0.5 = 1.000
```

**The final block is 50.19% — a coin, to three decimals of a binomial test.**

The decay in hit rate is the strongest time-trend in this project: rho −0.943 at
p 0.005, and it survives drop-the-tail at rho −0.900, p 0.037. That is the
opposite of §103.11's decay finding, which failed drop-the-tail and which I
therefore declined to assert. This one holds without the last fold, so the last
fold is not carrying it.

Note the two rows disagree in strength: hit rate decays cleanly, net does not
(rho −0.657, p 0.156, failing drop-the-tail). Net is far noisier than hit rate
because it multiplies by move size. The defensible claim is about **hit rate**,
and it is that the model's advantage on its most confident predictions fell
from roughly 9 points over a coin to zero across two and a half years.

### What this settles

§103.11 reserved the 2026 tranche for "one frozen spec" on this idea. **It
should not be spent.** The most confident 5% of predictions stopped working
before 2025 even began, and the tranche is 2026 data — the far side of a decay
that is already complete in the training era. A pre-registered test there would
be measuring the corpse.

That also resolves the tension I left open in §103.11, where the same single
fold was simultaneously killing the profit and being dismissed as too weak to
establish decay. With an honest threshold and the full chronology the two are
the same fact: the edge decayed, and fold 5 is where it finished decaying, not
an outlier that spoiled an otherwise good result.

A gradient that is real, measurable, mechanically sensible, and **gone** is the
most complete negative result in these notes. It is worth more than the nulls
that merely failed to find anything, because it explains why: there was
something there, it was small, and the market removed it.

---

## 103.22  06:47 CT — the decay does not replicate, which changes what §103.21 means

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 72 post-fix
signals.

§103.21 was written 15 minutes ago and its conclusion was strong enough to act
on, so it was reproduced on correlated instruments before being allowed to
stand. Identical code path, identical folds, thresholds fixed on training
confidence.

```
MNQ  hit% by fold: 58.85  59.83  57.59  57.09  54.15  50.19
     rho -0.943 (p 0.005)   drop-last -0.900 (p 0.037)   first3 58.76  last3 53.81

MES  hit% by fold: 45.71  52.57  46.38  53.68  48.00  51.71
     rho +0.371 (p 0.468)   drop-last +0.500 (p 0.391)   first3 48.22  last3 51.13

MYM  hit% by fold: 58.47  51.31  48.50  52.76  45.35  52.40
     rho -0.371 (p 0.468)   drop-last -0.700 (p 0.188)   first3 52.76  last3 50.17
```

**The decay is MNQ-only. And more damaging: MES and MYM never had the edge at
all.**

```
mean top-bucket hit rate, all six folds:
  MNQ  56.28%   range 50.19-59.83
  MES  49.68%   range 45.71-53.68
  MYM  51.46%   range 45.35-58.47

folds significantly above 50% (binomial, p<0.05):
  MES  none
  MYM  fold 0 only (58.47%, p 0.0094)
  MNQ  fold 0 (p 0.0093), fold 1 (p 0.0028), and others
```

### Why this matters more than the decay

§103.21 framed MNQ as a real edge that the market removed. That story requires
the edge to have existed. If the most confident 5% of a gradient-boosted model
genuinely predicted 30-minute direction at 59% in 2022-2023, the same features
on **MES and MYM — instruments that move together with MNQ at correlations
above 0.9 —** should show something. MES averages 49.68%, which is a coin, in
every single fold.

So the more probable reading is not "a real effect decayed" but **"MNQ's early
folds are the tail of a noise distribution, and the monotone ordering is a
coincidence in six points."** A monotone-ish sequence of six numbers is not
rare; and I tested three instruments, so I was sampling for the one that showed
a trend. Bonferroni puts MNQ's p at 0.015 — still small, but a corrected
p-value on a hypothesis formed after seeing the data is a weak instrument.

### The conclusion survives; its reason changes

§103.21 said the untouched 2026 tranche should not be spent on this idea. That
still holds, and now for a better reason. Not "the edge decayed before 2025 so
the tranche is on the far side of it" — that presumed the edge. Rather: **the
signal fails the most basic reproduction test available.** An index-futures
inefficiency visible in MNQ and invisible in MES is not an inefficiency; it is
a property of one fit.

This is the rule the notes already carry — reproduce before believing — applied
to my own result from a quarter of an hour ago, and it cost the result. §103.21
called it "the most complete negative result in these notes" on the grounds
that it explained *why* something vanished. It explained nothing of the kind.
What it documented was one instrument's noise arranged in a suggestive order.

The honest summary of the whole pipeline thread, §103.11 through here:

```
AUC edge over shuffled control      +0.016, survives the instrument gate
per-side lift over own base rate    small and positive on both sides
confidence -> hit-rate gradient     monotone, survives an honest threshold
                                    on MNQ; absent on MES; one fold on MYM
net per trade, non-overlapping      negative at every confidence level
                                    except a top bucket that does not replicate
```

Nothing here is tradeable and nothing here is established. The correct state
to leave the ML thread in is: **the 2026 tranche remains unspent, and there is
currently no candidate worth spending it on.**

---

## 103.23  06:59 CT — the rule's negative expectancy reproduces on all four instruments

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 94 post-fix
signals.

§103.16 measured the 4/4 rule on MNQ only, and §103.22 just demonstrated that a
one-instrument result on this data can be noise wearing a pattern. That standard
applies to a negative too: if the rule loses on MNQ but wins on MES, the MNQ
number is not a property of the rule. Same mechanics as §103.19 — enter only
when flat, 180s hold, 124-tick-equivalent stop, per-instrument point value,
per-instrument cost.

```
sym         n   net/tr      t   win%    gross   cost
MNQ    10,100   -0.711  -2.13   49.3   +0.674   1.39
MES    10,023   -1.620  -8.92   45.1   +0.012   1.63
MYM    10,208   -1.375  -9.76   45.1   +0.010   1.39
M2K    10,430   -1.290  -9.07   47.6   +0.095   1.39
```

**Negative on all four, t from −2.13 to −9.76, roughly 40,000 non-overlapping
trades.** This is the reproduced version of §103.16 and it holds. The rule the
bot arms with tomorrow does not work on any micro index future, not just this
one.

### MNQ looks least-bad again, and it is volatility, not skill

MNQ's gross of +$0.674 against +$0.012 for MES invites the reading that MNQ is
special — the same reading §103.22 just demolished for the ML result. Stripping
the volatility scaling:

```
sym    gross$   |move|$   gross/move   hit%   cost/move
MNQ    +0.615    25.63      +0.0240    51.2    0.0540
MES    +0.012    12.86      +0.0010    49.4    0.1270
MYM    +0.022    10.12      +0.0022    49.3    0.1368
M2K    +0.088    10.79      +0.0081    51.0    0.1284
```

`gross/|move|` is the directional edge with instrument size divided out, and
`cost/|move|` is the hurdle it has to clear. MNQ's edge is larger in those
units (+0.0240 vs +0.0010), but so is the reason: a 180-second MNQ move
averages $25.63 against $12.86 for MES, so the same fixed ~$1.39 cost is a much
smaller tax. **MNQ's advantage is that it moves more per dollar of fee, not
that the signal is better there.**

That is the same conclusion as research/103-the-live-session.md's movement-per-cost work and as the
09:30 ET window selection: the constants in this market price *risk*, and the
only lever that has ever measured as real is how much movement you get per unit
of fixed cost. It is not a directional edge and it does not become one.

Note that MNQ still fails: +0.0240 of edge against a 0.0540 hurdle. It is the
closest of the four to break-even and it is less than half way there.

### Where this leaves tomorrow

The armed run trades a rule that is now measured negative on four instruments,
across ~40,000 trades, at every hour of the day (§103.16), under every stop
level tested (§103.19), with the least-bad configuration being exactly the one
it is set to. The expected outcome remains −$2.99 for three trades with the
tail bounded at −$190.16.

Nothing about that is a reason to change anything before 08:29. The run is a
test of the machinery, the machinery was verified end-to-end at 05:58
(§103.18), and the rule's negativity is the most thoroughly established fact in
these notes — which is itself the useful result, since it was not established
this time yesterday.

---

## 103.24  07:05 CT — longer holds do cross zero, and it is not an edge

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 106 post-fix
signals.

§103.23 concluded the only lever that has ever measured as real here is
movement per unit of fixed cost. Cost is charged per *trade*, not per minute,
so a longer hold buys more movement for the same fee. That is a direct,
testable prediction: if the signal has any directional content, a long enough
hold should cross zero.

### It crosses zero

Net $/trade, armed-window entries, non-overlapping, no stop:

```
sym         3m       5m      10m      15m      30m      60m     120m
MNQ     -0.770   -0.691   -0.174   +0.591   +1.122   +4.085   +2.901
MES     -1.620   -1.838   -1.671   -1.125   -2.135   -1.042   -3.291
MYM     -1.363   -1.468   -1.252   -1.400   -0.846   +0.349   +0.006
M2K     -1.297   -1.148   -1.043   -0.789   -0.443   +0.663   +2.447
```

Three of four are positive at a 60-minute hold. Left there, that reads as a
finding: hold longer and the rule works.

### It is not an edge

The controls, on identical entry timestamps — `ALWAYS` goes long every time,
`COIN` picks a random side:

```
HOLD 60 MINUTES
sym        n     RULE      t   ALWAYS    COIN   RULE-ALWAYS       %long
MNQ     1523   +4.085  +1.09   -0.254  -1.364   +4.339 (t+0.83)    52.7
MES     1535   -1.042  -0.54   -0.770  -1.628   -0.272 (t-0.10)    55.0
MYM     1533   +0.349  +0.24   -0.433  -1.357   +0.781 (t+0.40)    53.5
M2K     1556   +0.663  +0.46   -1.146  -1.472   +1.808 (t+0.89)    50.1
```

**Not one t-statistic is significant. The largest is +1.09.** And RULE does not
beat ALWAYS at any conventional level either — the biggest gap is MNQ's +4.339
at t = +0.83.

The mechanism is visible in the n column. Going from a 3-minute hold to 60
minutes drops the sample from ~10,100 to ~1,523, because each entry now blocks
an hour, while the per-trade standard deviation grows roughly as the square
root of the hold. At 3 minutes the rule is significantly **negative** (t
−2.13); at 60 minutes it is insignificantly **positive** (t +1.09). Nothing
about the signal changed. The cost stopped dominating and the noise took over.

So the prediction from §103.23 was half right and the half that failed is the
important one. Longer holds *do* amortise the fixed fee — `ALWAYS` improves
from deeply negative to −0.254 on MNQ, which is drift almost paying the
commission. What they do not do is manufacture direction. **The rule's gross
content is zero; multiplying zero by a longer horizon gives zero with a wider
error bar.**

### "Just do the opposite" is also answered

```
FADE, net $/trade
sym         3m       5m      10m      15m      30m      60m     120m
MNQ     -2.000   -2.079   -2.596   -3.361   -3.892   -6.855   -5.671
MES     -1.645   -1.427   -1.594   -2.140   -1.130   -2.223   +0.026
MYM     -1.407   -1.302   -1.518   -1.370   -1.924   -3.119   -2.776
M2K     -1.473   -1.622   -1.727   -1.981   -2.327   -3.433   -5.217
```

Negative in 27 of 28 cells. This is the arithmetic people miss: when a rule
loses to *cost* rather than to being wrong, inverting it does not win — you pay
the same fee to take the opposite side of a coin. Fading only helps a rule that
is genuinely anti-predictive, and this one is not; it is indifferent.

### What this closes

The hold dimension is now exhausted alongside the stop dimension (§103.19) and
the hour dimension (§103.16). Three parameters swept, four instruments, and no
configuration is significantly positive. Combined with §103.23's cross-
instrument negative and §103.22's failed ML replication, there is nothing left
in the current specification to tune.

The armed run's settings are unaffected — 180s hold remains the configuration
whose economics were measured and quoted, and changing it now on a t = +1.09
would be exactly the mistake these notes exist to prevent.

---

## 103.25  07:19 CT — the entry condition itself contributes nothing establishable

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 128 post-fix
signals.

Every sweep so far — hour (§103.16), stop (§103.19), hold (§103.24) — varied a
parameter while assuming the 4/4 alignment entry carries information. That
assumption had never been tested. Three nulls at the 180-second hold the bot
actually runs, identical window, cost, and trade count:

```
RULE   enter on 4/4 alignment, take the aligned side
RANDT  enter at RANDOM times in the window, take whatever side holds there
       -> isolates entry TIMING
RANDS  enter on 4/4 alignment, take a RANDOM side
       -> isolates DIRECTION
BOTH   random time, random side
```

```
sym        n     RULE      t    RANDT    RANDS     BOTH
MNQ    10,100   -0.770  -2.20   -1.493   -1.411   -1.404
MES    10,023   -1.620  -8.92   -1.713   -1.617   -1.659
MYM    10,208   -1.363  -9.67   -1.474   -1.375   -1.388
M2K    10,430   -1.297  -9.08   -1.388   -1.383   -1.395
```

`RANDS` and `BOTH` both land at roughly −1.4, which is the cost. That is the
sanity check working: a random side has zero expected gross, so net is exactly
minus the fee.

### Scored against the null's spread, not its mean

A difference of means is not a test. Against each null distribution's own
standard deviation, 500 draws:

```
sym      RULE  RANDT mean     sd      z  RANDS mean     sd      z  edge/move
MNQ    -0.770      -1.489  0.340  +2.12      -1.391  0.346  +1.80   +0.0243
MES    -1.620      -1.721  0.184  +0.55      -1.632  0.179  +0.06   +0.0009
MYM    -1.363      -1.477  0.133  +0.86      -1.388  0.146  +0.17   +0.0025
M2K    -1.297      -1.391  0.130  +0.72      -1.382  0.146  +0.58   +0.0078
```

**On three of four instruments the entry is indistinguishable from random — z
between +0.06 and +0.86.** MNQ shows z = +2.12 against random timing and +1.80
against random direction, which is borderline before any correction and not
significant after one: four instruments were tested, so MNQ's one-sided
p of 0.017 becomes **0.068** under Bonferroni.

This is the identical shape as §103.22 — an effect present only in MNQ, absent
in the instruments that move with it above 0.9 correlation. Having just
retracted a finding for exactly that pattern, it would be incoherent to accept
this one.

### The size of the thing, even taken at face value

`edge/move` is the directional tilt with instrument volatility divided out, and
§103.23 established the hurdle it must clear:

```
sym    edge/move   cost/move   edge as % of hurdle
MNQ      +0.0243      0.0540          45%
MES      +0.0009      0.1270           1%
MYM      +0.0025      0.1368           2%
M2K      +0.0078      0.1284           6%
```

Even granting MNQ's marginal z, the entry supplies **45% of the cost it needs
to cover**, and 1-6% on the others. There is no version of this where tuning
closes that gap, because the gap is not a tuning parameter — it is the fee
schedule against a signal whose directional content rounds to nothing.

### What the bot is, stated plainly

At the settings that arm in 67 minutes, `bot2` is within about half a standard
deviation of a random-entry, random-side trader paying $1.39 a round turn, on
three of four instruments, and within two standard deviations on the fourth.
The machinery around it — the governor's bounds, the reconcile path, the stop
placement, the veto — is sound and was verified end-to-end (§103.17, §103.18).
The signal it protects is not.

That is worth having established before the run rather than after. It does not
change what happens at 08:29: the caps hold the downside to $190.16, the
expected cost is $2.99, and the purpose was always to test the machinery.

---

## 103.26  07:33 CT — with no edge established, the account is a geometry problem, and the governor is on the wrong side of it

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 138 post-fix
signals.

§103.25 settled that the entry has no establishable directional content. That
removes the last reason to treat this as a forecasting problem and makes it a
pure pass/fail geometry, recomputed at the **current** account state (which has
moved — balance 49,052.62, not the 49,023.84 `the_actual_game.py` was written
against).

```
balance  49,052.62     floor 48,000     target 53,000
room     $1,052.62     need  $3,947.38
FAIR-GAME CEILING  room/(room+need) = 21.05%
```

That ceiling is a ceiling, not a forecast. Cost can only move you down from it,
and it is independent of bet size, stop, target, or number of trades — research/87-geometry-is-frequency.md
and confirmed to four decimals in research/100-the-tape-we-never-tested.md.

### Bet size is the only lever, and it is monotone

```
1 lot  40t bracket   risk $ 20    P(pass)  0.0%   P(bust) 99.9%
1 lot  80t           risk $ 40    P(pass)  0.1%   P(bust) 99.3%
1 lot 120t           risk $ 60    P(pass)  1.5%   P(bust) 98.4%
1 lot 124t           risk $ 62    P(pass)  1.8%   P(bust) 98.0%   <- armed config
1 lot 200t           risk $100    P(pass)  7.1%   P(bust) 92.9%
1 lot 400t           risk $200    P(pass) 12.1%   P(bust) 87.9%
5 lots 400t          risk $1,000  P(pass) 19.1%   P(bust) 80.9%
```

The best tested policy lands **1.9 points below the fair ceiling, and all 1.9
points are cost.** The timid extreme is 0.0% pass and 99.9% bust — Dubins-Savage
reproduced exactly: in a sub-fair game with a target, small repeated bets are
optimal at losing.

### The conflict this exposes

```
governor's own cap:  DLL / max_losses = $333 risk per trade (§103.17)

policies it permits          P(pass)
  5 lots 120t, risk $300      10.5%
  3 lots 200t, risk $300      12.1%
  2 lots 300t, risk $300      12.9%

policy it forbids
  5 lots 400t, risk $1,000    19.1%
```

**The governor forbids the P(pass)-maximising bet**, because that bet stakes the
entire daily loss limit in one trade — precisely what the governor exists to
prevent, and precisely what the 09-13 25-lot event (§103.15, −$980.50, within
$19.50 of a DLL breach) demonstrates the account can do.

Both things are correct at once and the tension is not resolvable by tuning.
The governor optimises **survival**; bold play optimises **passing**. With no
edge, survival has no terminal value — an account that never busts and never
reaches 53,000 is worth the same as one that busts — so the two objectives
genuinely diverge, and the divergence is a consequence of the no-edge finding
rather than a flaw in either component.

### Where the armed configuration sits

At 1 lot with a 124-tick stop, the armed run occupies the **1.8% P(pass)** row.
That is close to the timid extreme, and it is the correct setting for what
tonight's run is for — a machinery test whose worst case is bounded at $190.16
(§103.19). It is the wrong setting for passing the account, and those are
different goals that should not be conflated when the results come in at 09:59.

Stated as a decision rather than a measurement: **if the objective is to pass
this account, the evidence says stop trading a signal and place a small number
of large bracketed bets, accepting ~19% and an 81% bust rate.** If the
objective is to keep the account alive while research continues, the current
configuration is right and the expected cost of doing so is about $3 per
session. Nothing in tonight's work supports a third option where a signal earns
the difference.

---

## 103.27  07:47 CT — the spread does compress into the open, and §103.3 was measuring the wrong statistic

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 154 post-fix
signals. The live line at 07:45 printed `spr 1.59` against 2.2-2.7 all night,
which is what prompted resolving the test §103.9 left open.

### A data defect found first

The raw table showed hours 13-15 ET with a **mean spread of 0.62-0.69 while the
median was 2.00**, and a 10th percentile of −8.00 ticks. A negative spread is a
crossed book. The snapshot schema carries a `crossed` flag that I had not been
using:

```
274,514 snapshots
flagged crossed:                       9,759  (3.56%)
spread <= 0 arithmetically:            9,759  (3.56%)
agreement between flag and arithmetic:  100.00%

crossed by hour:  13 ET 9.9%   14 ET 9.9%   15 ET 10.6%   16 ET 6.6%
                  min observed spread -32 ticks
```

The crossings are concentrated entirely in the afternoon and absent overnight,
which makes them a capture artifact rather than a market state — a genuinely
crossed MNQ book for 10% of an afternoon is not credible. Every spread figure
in these notes that used a *mean* over afternoon hours is contaminated;
figures that used medians are not, because 3.56% of outliers cannot move a
median. All numbers below exclude flagged-crossed snapshots.

### The finding, on clean data

```
 hr       n  median   mean  %1-tick   %>=3
  3   3,576    2.00   2.36     1.5%  37.0%
  6   7,151    2.00   2.49     1.0%  49.4%
  8   6,351    2.00   2.19     6.8%  25.8%
  9  20,192    2.00   2.01    14.6%  13.7%   <- RTH open
 10  32,183    2.00   1.85    24.5%   8.9%
 11  32,310    2.00   1.78    31.4%   7.9%
 12  32,172    2.00   1.71    38.1%   8.0%
 13  28,740    2.00   1.63    43.5%   6.7%
 22   3,577    2.00   1.88    13.8%   1.8%
```

**The median is 2.00 at every single hour of the day. The distribution is not
remotely the same.** The share of seconds quoted 1 tick wide runs from **1.0%
at 06 ET to 43.5% at 13 ET** — a 43-fold difference — and the share at 3 ticks
or wider runs the other way, 49.4% overnight against 6.7% in the afternoon.

So §103.3's statement — "spread does not vary much by hour; movement does" —
is **half wrong, and wrong in the more interesting half.** The median genuinely
does not move, and I reported the median repeatedly as though it settled the
question. It settles nothing: a distribution pinned at 2.00 by tick
discretisation can shift almost all of its mass and leave the median untouched.
Mann-Whitney on open-hours versus overnight returns p = 0, and the mean
difference is −0.318 ticks, about $0.159 per side.

### What it is worth

Around $0.16 per side, so roughly **$0.32 per round turn** moving from an
overnight spread regime to an RTH one. Against a $1.385 all-in cost that is
23% of the total — real, and in the same direction as everything else that has
survived in these notes: it is a *cost* effect, not a directional one.

It also compounds with §103.16's movement result rather than duplicating it.
The open is better on two independent axes — more movement per trade and a
tighter quoted spread — and neither makes the signal predictive. The correct
reading stays the one from §103.23: the constants in this market price
execution, and execution quality is the only thing repeated measurement has
ever confirmed.

### Correction to carry forward

Any future spread claim reports **the share of time at 1 tick and at ≥3 ticks**,
not the median, and excludes `crossed` snapshots. The median is a statistic
this instrument cannot vary, so measuring it answers a question nobody asked.

---

## 103.28  07:58 CT — the slippage constant measured against live fills: consistent, and far too few fills to confirm

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 31 minutes to
the handoff.

§103.27 showed the spread's distribution moves 43-fold across the day while its
median never budges. That puts weight on `SLIP_TICKS_RT = 0.33`, a flat
constant in `globex_bench` that feeds `COST = $1.385` and therefore every net
figure in these notes. Ten live fills exist; they can be checked against it.

### The first measurement was wrong and the error is instructive

Matching each fill to the nearest *decision cycle* within 60 seconds gave a
mean slippage of **−10.333 ticks** — fills apparently 10 ticks BETTER than
quoted, every time. That is not slippage; it is price drift between a decision
and a fill up to a minute later, plus the fact that exits are timed closes with
no decision record of their own. The 06:00:30 exit showed −49 ticks purely
because price rose 12 points during the 2-minute hold.

A number that large and that one-sided is not a finding, it is a sign the
reference is wrong. Slippage must be measured against **the quoted touch at the
instant of the fill**, which the 1 Hz depth capture provides.

### Measured properly

```
fill (CT)         side      fill       bid       ask    dt  slip(t)
09-15 03:36:07   SELL  29278.25  29278.50  29279.00   0.4    +1.00
09-15 03:36:52    BUY  29275.75  29276.00  29276.50   0.5    -3.00
09-15 03:41:48   SELL  29277.00  29277.50  29278.00   0.1    +2.00
09-15 03:42:29    BUY  29275.00  29274.50  29275.00   0.0    +0.00
09-15 05:58:29    BUY  29391.00  29390.75  29391.25   0.0    -1.00
09-15 06:00:30   SELL  29406.00  29406.50  29407.00   0.2    +2.00

n=6   mean +0.167 ticks/side   median +0.500
round-turn slippage implied:  +0.333 ticks = $0.167
assumption in globex_bench:    0.33 ticks = $0.165
```

**The measured value lands on the assumption to three decimal places.** That is
a coincidence at this sample size and should be read as one:

```
sd 1.941 ticks/side   se 0.792
95% CI per side      [-1.386, +1.720] ticks
95% CI round turn    [-$1.386, +$1.720]
```

The interval spans from meaningful price improvement to more than ten times the
assumed cost. **n = 6 confirms nothing.** What it does do is fail to
*contradict* the constant, which is worth recording given that the constant has
been load-bearing for hundreds of figures and had never been checked against a
fill.

### Why it matters that the interval is wide

```
slip 0.00t RT -> COST $1.220
slip 0.33t RT -> COST $1.385      <- assumed
slip 1.00t RT -> COST $1.720
slip 2.00t RT -> COST $2.220
```

Every hourly expectancy in §103.16 sits between −0.905 and −2.005. A slippage
of 2 ticks per round turn instead of 0.33 would push the armed window from
−0.905 to about −1.74, and a slippage of zero would lift it to −0.74. **None of
those cross zero**, so the conclusion is insensitive to the constant across its
entire plausible range — which is the useful thing to know, and more useful
than a tight estimate would have been.

### A capture gap worth fixing

Four of the ten fills had no depth snapshot within two seconds: the two 09-13
fills are 46,533 seconds from the nearest capture (13 hours), and the 03:15
probe pair is 379 and 363 seconds away. The recorder is not running
continuously, so fills placed outside its windows cannot be checked this way at
all.

That is the reason the slippage sample is 6 and not 10, and it is the cheapest
available improvement to the cost model: run the depth recorder whenever the
bot can trade, so every fill has a quoted touch beside it. Not a change to make
31 minutes before arming, but the one to make first afterwards.

---

## 103.29  08:04 CT — the spread compression reproduces on an independent source, and it steps at 08:30 ET not 09:30

Health: four processes alive, HANDS_OFF absent, flat, $<REDACTED>. 25 minutes to
the handoff.

§103.27 measured spread compression on the historical depth capture. Tonight's
shadow log is a separate source — `bot2`'s own micro readings, a different code
path, a different night, computed by different code than the depth recorder. It
is the reproduction test this project keeps insisting on, applied to a finding
three hours old.

```
tonight's shadow readings, 573 samples, 04:23-09:03 ET

 ET hr     n    mean  median    min
     4    78    2.35    2.34   2.13
     5   125    2.46    2.46   2.10
     6   119    2.32    2.32   2.07
     7   125    2.23    2.24   1.95
     8   118    2.09    2.16   1.54
     9     8    1.73    1.73   1.62
```

```
03:00-07:00 ET  n=322  mean 2.381
08:30-09:30 ET  n= 67  mean 1.906
difference  -0.474 ticks   Mann-Whitney p = 1.56e-25

§103.27 predicted from historical depth:  -0.318 ticks
```

**Same direction, same order of magnitude, from data §103.27 never saw.** The
live effect is somewhat larger (−0.474 against −0.318), which is expected: the
historical comparison averaged hours 09-11 ET against a broad overnight block,
while this measures the hour immediately around the open.

Note the two sources measure slightly different things — `bot2`'s
`spread_ticks` is a rolling average over its sample window, so its minimum is
1.54 rather than the 1.00 the raw depth capture records. Medians track means
here for that reason. The agreement is therefore on the *shape*, which is the
part that was in doubt.

### The compression is a step, not a ramp

```
06:00-06:30 ET   mean 2.32
06:30-07:00 ET   mean 2.31
07:00-07:30 ET   mean 2.22
07:30-08:00 ET   mean 2.25
08:00-08:30 ET   mean 2.26
08:30-09:00 ET   mean 1.93   <- step
09:00-09:30 ET   mean 1.73
```

Flat at 2.2-2.3 for two and a half hours, then a **0.33-tick drop inside a
single 30-minute bucket at 08:30 ET**, and further compression after. That is
one hour *before* the equity open, and it is exactly when US macro releases
print and when liquidity providers come online for the US session.

So "compresses into the open" is imprecise. The book tightens at **08:30 ET**
and the 09:30 open inherits an already-tight market rather than creating one.
This was not visible in §103.27's hourly aggregation — an hourly bucket
straddling the step averages it away, which is the same resolution problem as
the median.

### Consequence

The armed window (09:29-10:59 ET) sits entirely inside the compressed regime,
so §103.27's $0.32-per-round-turn estimate applies to it in full. Nothing about
the signal changes; this is the execution axis again, and it remains the only
axis where repeated measurement has produced a consistent, reproducible effect.

Worth recording as the night's one positive reproduction: of everything tested
since 04:12 — VWAP, the depth stream's forward content, the ML calibration
gradient, the 4/4 entry, the hold sweep — the only claim that has survived
being re-measured against fresh data is **that execution is cheaper in the US
morning.** Every directional claim failed.

---

## 103.30  08:19 CT — pre-arm verification, and the stop tightens mid-window

Ten minutes to the handoff. Final state check rather than a new thread.

```
armed flock                     free (the 05:58 test released it)
stray `bot2.py --arm` processes none
account                         0 positions, 0 open orders
balance $<REDACTED>   room to floor $1,052.62
unit tests                      27, all passing
HANDS_OFF                       absent -> the bot will trade
four processes                  alive
```

### One thing not previously noted: the stop changes inside the armed window

```
09:00 ET   min_stop 124t   max_stop 133t   gov cap 5 lots   1 lot risks $62.00  (6.2% of DLL)
10:00 ET   min_stop 112t   max_stop 133t   gov cap 5 lots   1 lot risks $56.00  (5.6% of DLL)
```

`bot2` calls `gov.decide(now_et.hour)` fresh on every cycle, so at 10:00 ET the
stop floor drops from 124 to 112 ticks as the hour's measured adverse excursion
changes. Trades taken in the first half of the window will carry a wider stop
than trades taken in the second half, and the worst-case arithmetic in §103.19
(3 x (124t x $0.50 + $1.385) = $190.16) is therefore an **upper** bound — the
true maximum is lower if any trade lands after 10:00 ET.

This is correct behaviour, not a defect: the stop tracks the hour it is placed
in. It is recorded because a reader comparing two trades' stops in the armed
log would otherwise have reason to suspect one of them was misconfigured, and
tonight has produced enough genuine config errors (§103.10, §103.14, §103.20)
to make that a reasonable suspicion.

### What the armed log should show if everything is working

Stated in advance so the 09:59 reading is a check rather than a rationalisation:

```
arms                08:29:41 CT + one shadow cycle, so ~08:30:15 CT
signal rate         ~92% chance of at least one 4/4 bar in the window (§103.14)
                    89% chance the 3-trade cap binds rather than signal scarcity
per trade           1 lot, stop 124t before 10:00 ET / 112t after
                    protective stop as a SEPARATE order within ~2s of fill (§103.18)
expected outcome    -$2.99 for three trades, P(green) 46.7% (§103.19)
bounded loss        <= $190.16, or 19.0% of the DLL
```

If the log shows a position with no working order, a size above 1, more than 3
trades, or a stop outside 112-133 ticks, something is wrong and the run should
be stopped with `touch HANDS_OFF`. Anything inside those bounds — including a
loss — is the machinery behaving as measured.

---

## 103.31  08:32 CT — ARMED. Handoff clean, no trades yet, and the open is wider than the pre-open

**The armed phase is live.** `run_session` completed the shadow phase at
08:30:08 CT and spawned armed pid 56379.

```
08:30:08 CT  shadow phase done; arming
             armed pid 56379
             bot2 - ARMED   balance $<REDACTED>   room $1,052.62
             every 30s for 90m   max 3 trades   hard lot cap 1
```

Process set is four, as before — the shadow bot2 (96265) exited on its
wall-clock deadline exactly as designed and the armed process replaced it:

```
depth_recorder    (72142)  alive
shadow_governor   (56922)  alive
run_session       (96263)  alive
bot2 ARMED        (56379)  alive
```

Every pre-arm bound in §103.30 is satisfied: caps read `max 3 trades`, `hard
lot cap 1`, the balance and room match, and HANDS_OFF is absent.

### No trades yet

```
08:30:09  px 29401.25  15m-1 60m-1 6h+1 1d+1  agree +0.00  ofi  -55  spr 2.19  -- x0
08:30:40  px 29404.00  15m-1 60m-1 6h+1 1d+1  agree +0.00  ofi -124  spr 2.41  -- x0
08:31:11  px 29392.75  15m-1 60m-1 6h+1 1d+1  agree +0.00  ofi -438  spr 2.43  -- x0
08:31:42  px 29388.50  15m-1 60m-1 6h+1 1d+1  agree +0.00  ofi -876  spr 2.15  -- x0

5 cycles, 0 signals.  account: 0 positions, 0 open orders
balance $<REDACTED>   room $1,052.62   day P&L +$28.78 against a $1,000 DLL
```

Agreement is pinned at exactly 0.00 — the two short legs down, the two long
legs up. Per §103.14 the window has a ~92% chance of producing at least one
signal across 90 minutes, so five flat cycles in the first two minutes is
uninformative.

OFI is worth noting for its size rather than its meaning: **−876 on the third
cycle**, against a median of 0 and a |OFI| > 200 rate of 0% measured overnight
(§103.9). That is heavy one-sided selling into the open. §103.13 established
OFI carries no forward content at any horizon tested, so the bot correctly does
not consult it for direction — recorded because a −876 reading looks like
information and is not.

### An observation that complicates §103.29

```
08:03 CT (09:03 ET pre-open)   spr 1.62-1.65
08:30 CT (09:30 ET at open)    spr 2.15-2.43, mean 2.22 over 5 cycles
```

The book is **wider at the open than it was half an hour before it.** §103.29
measured 08:30-09:30 ET at mean 1.906 and concluded the 09:30 open inherits an
already-tight market. That holds for the hour as a block, but the first minutes
of the cash open are evidently not the tight part of it — volatility widens the
quote right at the bell.

This is a resolution problem again, the third tonight (the median in §103.27,
the hourly bucket in §103.29, now the sub-hour structure here). Each time, a
statistic computed at one granularity concealed structure at a finer one. I am
not going to claim a within-hour spread shape from five cycles; it is logged as
a question for the depth capture, which has the resolution to answer it
properly and now has today's open recorded.

---

## 103.32  08:46 CT — two armed trades, one closed at −$20.22, one open and protected

**Position open and PROTECTED.** Verified against the API, not inferred from
the log:

```
position  CON.F.US.MNQ.Z26  size 1  avg 29,422.75  (long)
order     id 3526180305  type 4 (stop)  side 1 (sell)  size 1  stopPrice 29,391.75
```

Stop is 31.00 points = **124 ticks** below the fill, matching the governor's
09:00 ET floor exactly (§103.30). One lot, one stop, no orphans.

### Trade 1, closed

```
08:38:55  px 29432.75  15m+1 60m+1 6h+1 1d+1  agree +1.00  ofi +254  spr 1.87  ->  buy x1
          order 3526074833 accepted
          protective stop 3526075183 at 29,401.75 (124 ticks, $62 risk)
08:41:57  SELL x1 @ 29,423.25
          flat, stop cleared
          trade P&L -$20.22   consec losses 1
```

Entry 29,432.75, exit 29,423.25 after 3 minutes 1 second — the 180-second hold
expiring, not the stop. Gross −$19.00, cost $1.22, **all-in −$20.22**. The stop
at 29,401.75 was never approached; the low of the hold was well inside it.

### Trade 2, live

```
08:44:06  px 29422.00  15m+1 60m+1 6h+1 1d+1  agree +1.00  ofi +259  spr 1.70  ->  buy x1
          order 3526180108 accepted
          protective stop 3526180305 at 29,391.75 (124 ticks, $62 risk)
08:44:07  BUY x1 @ 29,422.75
```

### Account

```
balance $<REDACTED>      (start-of-day 49,023.84)
room        $1,031.79       to the 48,000 floor
day P&L     +$7.95          against a $1,000 DLL -- 0.8% consumed
trades      2 of 3
```

The day is still green only because of the 05:58 machinery-test trade
(+$28.78); the armed run itself is **−$20.22 realised** with one position open.

Reconciliation of the armed fills:

```
gross P&L  -19.00
fees        -1.08   (3 sides x $0.36)
commissions -0.75   (3 sides x $0.25)
all-in     -20.83   (one side still open, so this includes the entry cost of trade 2)
```

### Reading it against the pre-registered expectation

§103.30 said a loss inside the bounds is the machinery behaving as measured.
−$20.22 on one trade is a **0.52-sigma draw** against the armed-window
distribution (mean −0.76, sd 36.13, §103.19) and sits between the 25th and 50th
percentiles. It is the most ordinary outcome available and carries no
information about the rule, which §103.20 established would need ~5,000 trades
to say anything about.

Both entries were 4/4 long with OFI strongly positive (+254, +259) — a reversal
from the −876 selling at the open. Both fired within six minutes of each other
as the legs realigned, which is the clustering §103.20 warned makes consecutive
trades much less independent than they look. If the third trade fires soon it
will be a third observation of the same episode, not a third sample.

All four processes alive, HANDS_OFF absent, 22 cycles, 2 signals, no errors, no
orphans, no naked interval observed.

---

## 103.33  08:57 CT — both armed trades closed, +$1.06 all-in, flat and clean

```
OPEN POSITIONS 0   OPEN ORDERS 0   -- flat, no orphans
balance $<REDACTED>   room $1,053.68   day P&L +$29.84 against a $1,000 DLL
41 cycles, 2 signals, 2 orders sent, 2 of 3 trades used, 0 errors
```

### The two trades, reconciled against the API

```
08:38:56  BUY  x1 @ 29,432.75   fee 0.36  comm 0.25
08:41:57  SELL x1 @ 29,423.25   fee 0.36  comm 0.25   P&L -19.00  -> all-in -20.22
08:44:07  BUY  x1 @ 29,422.75   fee 0.36  comm 0.25
08:47:08  SELL x1 @ 29,434.00   fee 0.36  comm 0.25   P&L +22.50  -> all-in +21.28

gross +3.50   fees 1.44   commissions 1.00   ALL-IN +1.06
per trade: +0.530
```

Both exits were the 180-second hold expiring at 3m01s — **neither stop was
touched**, and both stops cleared on close leaving no orphan. Every fill carried
$0.36 fees + $0.25 commissions, confirming $0.61/side for the fourth
independent time.

### What it does and does not mean

```
trade 1  -20.22  ->  -0.54 sigma
trade 2  +21.28  ->  +0.61 sigma
sum      + 1.06  ->  +0.05 sigma on a 2-trade sum
mean     + 0.530   se 25.55   95% CI [-49.5, +50.6]
```

Against the armed-window distribution (mean −0.760, sd 36.13, §103.19), both
trades are within 0.61 sigma and the pair sums to **0.05 sigma** — as close to
the centre of the predicted distribution as two draws can land. The 95%
interval on the mean spans ±$50. The backtest's −$0.760 sits inside it, as does
zero, as does almost everything.

**+$1.06 is not evidence the rule works.** §103.20's arithmetic stands: ~5,000
trades to resolve a $1.00/trade effect, ~1,671 sessions at three trades each.
Two trades resolve nothing, and the pre-registration in §103.30 exists so that a
green number gets read the same way a red one would have been.

### The machinery, which is what this run was for

Every bound held:

```
size                1 lot           (governor cap was 5; --max-lots 1 bound)
stop                124 ticks       matching the 09:00 ET floor exactly, both trades
protection          verified live   position + stop confirmed via API at 08:46
trade count         2 of 3          cap not yet reached
exits               hold expiry     stops placed, never hit, cleared on close
orphans             none
naked intervals     none observed
errors              none
DLL consumed        0.8% at worst
```

That is the full sequence §103.18 verified in isolation at 05:58, now executed
twice unattended in live conditions. The machinery works.

One trade remains available with 62 minutes left in the window.

---

## 103.34  09:04 CT — armed run complete at the 3-trade cap: −$27.16, flat, every bound held

The trade cap is reached. `bot2` will take no further positions this session
though the window runs to 09:59.

```
OPEN POSITIONS 0   OPEN ORDERS 0   -- flat, no orphans
balance $<REDACTED>   room $1,025.46   day P&L +$1.62 against a $1,000 DLL
48 cycles, 3 signals, 3 orders, 0 errors
```

### All three trades, reconciled against the API

```
08:38:56  BUY  x1 @ 29,432.75      stop 29,401.75 (124t)
08:41:57  SELL x1 @ 29,423.25      P&L -19.00  -> all-in -20.22
08:44:07  BUY  x1 @ 29,422.75      stop 29,391.75 (124t)
08:47:08  SELL x1 @ 29,434.00      P&L +22.50  -> all-in +21.28
08:58:04  BUY  x1 @ 29,433.50      stop 29,402.50 (124t)
09:01:05  SELL x1 @ 29,420.00      P&L -27.00  -> all-in -28.22

gross -23.50   fees 2.16   commissions 1.50   ALL-IN -27.16
per trade: -9.053
```

All three were 4/4 **long**. All three exited on the 180-second hold expiring at
3m01s; **no stop was ever touched.** Six sides, every one $0.36 + $0.25 —
$0.61/side confirmed for the fifth time.

### Against the pre-registered forecast

```
trade 1  -20.22  ->  -0.54 sigma
trade 2  +21.28  ->  +0.61 sigma
trade 3  -28.22  ->  -0.76 sigma
session  -27.16  ->  -0.40 sigma on a 3-trade sum

§103.19 forecast:  mean -2.99   median -4.90   P(green) 46.7%   5th pct -102.66
observed -27.16 lands around the 30-35th percentile of that distribution
```

No trade exceeded 0.76 sigma. The session sits **0.40 sigma below its predicted
mean** — an unremarkable draw, and squarely inside the interval written down at
08:19 before any of it happened.

Per-trade mean is −$9.05 with a standard error of $15.34; the 95% interval is
**[−$39.1, +$21.0]**, which contains the backtest's −$0.760, contains zero, and
contains most hypotheses anyone could propose. Three trades resolve nothing,
exactly as §103.20 computed.

Worth stating plainly because the sign is now negative: **this is the same
non-result that +$1.06 was ninety minutes ago.** Had the third trade won, the
session would have finished green and the correct reading would have been
identical. The pre-registration in §103.30 exists for precisely this, and it
held in both directions.

### Every bound in §103.30 held

```
size              1 lot every trade      (governor cap 5, --max-lots 1 bound)
stop              124 ticks, all three   matching the 09:00 ET floor exactly
protection        verified live at 08:46 -- position + stop confirmed via API
trade count       3, then stopped        cap enforced
exits             hold expiry            stops placed, never hit, cleared on close
orphans           none
naked intervals   none observed
errors            none
DLL consumed      2.7% at worst
floor             $1,025.46 of room, never approached
```

Nothing in the log falls outside the bounds that would have called for
`touch HANDS_OFF`. The machinery — reconcile-before-decide, the size cap, the
separate protective stop, the hour-indexed stop floor, the trade counter — ran
unattended for 90 minutes and did exactly what it was measured to do.

The signal remains what §103.25 established it to be: indistinguishable from
random entry on three of four instruments. The bot executed a rule with no
directional content, correctly, cheaply, and within every limit. That was the
whole objective of the run and it is met.

---

## 103.35  09:19 CT — today's low signal count explained, and a t = +9.66 that is pure look-ahead

Health: four processes alive, HANDS_OFF absent, flat, 3 of 3 trades used, cap
holding. 76 cycles, no errors.

### Why only three signals

```
armed-window agreement, live:     history (09:30-10:17 ET, 1,268 days):
  0.00     57 cycles  75.0%         19.8%
 |0.50|    15 cycles  19.7%         41.7%
 |0.75|     1 cycle    1.3%          0.2%
 |1.00|     3 cycles   3.9%         37.9%
```

Today produced 4/4 alignment on 3.9% of cycles against a historical mean of
37.9%. My first instinct was a binomial test, which returned p < 0.0001 and is
**invalid** — 76 cycles across 38 minutes of slow-moving legs are nowhere near
76 independent draws. The correct null is the distribution of *per-day* rates:

```
per-day aligned rate, 09:30-10:17 ET, 1,268 days
mean 37.9%   median 35.4%
p5 0.0%   p25 8.3%   p50 35.4%   p75 62.5%   p95 89.6%
days with ZERO aligned bars: 17.3%
```

**Today at 3.9% sits at the 20.5th percentile — unremarkable.** The "37%"
figure quoted in §103.14 is a mean over a distribution running from 0% to 90%,
and a quarter of all days fall below 8.3%. Quoting the mean as though it
describes a typical day was misleading, and today is the correction.

What *is* unusual is the 0.00 rate: 75.0% of cycles with exactly two legs up
and two down, against a historical p99 of 69.4%. **Roughly a 1-in-158 day on
that axis** — the two short legs spent the morning opposing the two long ones.
That is the mechanical reason the bot found only three entries.

### The trap that came next

Splitting historical days by their chop rate produced this:

```
chop  days (top quartile 0.00)     n=  800   net/trade -15.774   t -9.53
trend days (bottom quartile)       n=3,339   net/trade  +6.575   t +9.66
```

**+$6.58 per trade at t = +9.66** — by a wide margin the largest number
produced tonight, on a rule established as worthless six hours ago.

It is entirely an artifact. The day's chop rate is computed over the **whole**
09:30-10:17 window, so a trade at 09:35 is being classified using information
from 10:17. You cannot know at entry which quartile the day will land in. Two
causal reformulations:

```
A) classify by YESTERDAY's chop rate
   chop  (prev-day >= p75)      n=1,935   net -1.040   t -1.08
   trend (prev-day <= p25)      n=1,909   net -1.227   t -1.27

B) classify by the FIRST 10 MINUTES, trade 09:40 onward only
   chop  (first-10min >= p75)   n=1,277   net -2.778   t -2.38
   trend (first-10min <= p25)   n=2,927   net +0.286   t +0.40
```

**Both collapse.** Yesterday's chop carries no information at all — the two
arms are −1.04 and −1.23, statistically identical and both negative. The
first-10-minutes version retains a weak asymmetry (chop days genuinely worse at
t −2.38) but the trend arm is +0.286 at t = +0.40, which is nothing. Knowing
the morning has started choppy tells you when *not* to trade; it does not
produce a positive cell.

So the +$6.58 was the future leaking into the classifier, and the honest
residual is: **avoid the choppiest mornings, and the rest is still zero.**

This is the cleanest demonstration in these notes of how large a look-ahead
artifact can be. t = +9.66 is not a marginal signal that needs careful
adjudication — it is nine standard errors, the kind of number that would end an
investigation in the other direction. It survived less than ten minutes of
asking what was knowable at entry. Every conditioning variable in future work
gets that question first, before the t-statistic is computed rather than after.

---

## 103.36  09:33 CT — the chop filter is MNQ-only, and its "good" arm is negative everywhere else

Health: four processes alive, HANDS_OFF absent, flat, 3 of 3 trades, cap
holding, 102 cycles, **0 error lines**.

§103.35 left one causal residual: days whose first ten minutes are choppy trade
worse for the rest of the window. Classifier uses 09:30-09:39 only, trades
09:40-10:17, so nothing looks forward. Reproduced across instruments, which is
the test that decided §103.22 and §103.23 in opposite directions.

```
sym  arm        n     net/tr      t        gap (trend - chop)
MNQ  chop     978     -3.119  -2.59
MNQ  trend  2,390     +0.626  +0.89        +3.745
MES  chop     948     -1.723  -2.73
MES  trend  2,460     -1.305  -3.45        +0.418
MYM  chop     931     -1.145  -2.44
MYM  trend  2,525     -1.377  -4.78        -0.232
M2K  chop     974     -1.315  -2.58
M2K  trend  2,522     -1.214  -4.15        +0.101
```

### Two things are true and only one of them matters

**The chop arm is negative on all four instruments**, t between −2.44 and
−2.73. That looks like reproduction. It is not, because **the trend arm is also
negative on three of four**, with stronger t-statistics than the chop arm
(−3.45, −4.78, −4.15). If both arms lose, "chop days lose" identifies nothing;
it is a restatement of the rule losing everywhere, which §103.23 already
established.

The claim that would matter is the **differential** — that chop days are
distinguishably worse than trend days, so the split carries information:

```
sym      gap      se   t_gap       p      Bonferroni x4
MNQ   +3.745   1.395   +2.69   0.007         0.029
MES   +0.418   0.736   +0.57   0.570
MYM   -0.232   0.551   -0.42   0.674
M2K   +0.101   0.588   +0.17   0.864
```

**MNQ +3.745 at p 0.007, and essentially zero on the other three** — +0.418,
−0.232, +0.101, none within a standard error of significance. One of them has
the wrong sign.

MNQ survives Bonferroni at p = 0.029. It is the third time tonight a result has
been MNQ-only (§103.22 the ML decay, §103.25 the entry condition, now this),
and the third time the correlated instruments showed nothing. A regime effect
that changes MNQ's behaviour by $3.75 a trade while leaving MES unmoved at
+$0.42 is not a regime effect.

### And the arm you would actually trade is not positive

Even granting MNQ's differential, the trend arm is **+0.626 at t = +0.89.** The
filter does not produce a cell worth trading; it produces a slightly-less-bad
half of a bad rule, on one instrument, at a t-statistic that would not have been
worth a paragraph in any other section tonight.

The operationally honest residual is unchanged from §103.35, and is a negative
instruction rather than a positive one: **choppy mornings are worse, and
knowing that tells you when not to trade, not when to.** Today was a 1-in-158
chop morning and the bot took three trades for −$27.16, which is that
instruction being ignored — though at 1 lot and a 2.7% DLL draw, deliberately
so.

### Tally of MNQ-only results

```
§103.22  ML calibration decay      MNQ rho -0.943 (p 0.005)   MES/MYM: nothing
§103.25  4/4 entry vs random       MNQ z +2.12                MES/MYM/M2K z +0.06..+0.86
§103.36  chop/trend differential   MNQ +3.745 (p 0.007)       MES/MYM/M2K ~0
```

Three independent tests, three MNQ-only positives, zero replications. Either
MNQ is genuinely different from the instruments it correlates with above 0.9 —
for which there is no mechanism on offer — or MNQ is where I have been looking
hardest, and this is what looking hardest produces.

---

## 103.37  09:49 CT — why the MNQ-only pattern is noise, argued properly instead of asserted

Health: four processes alive, HANDS_OFF absent, flat, 3 of 3 trades, cap
holding, 129 cycles, **0 error lines**. Ten minutes to the window close.

§103.36 ended on a rhetorical either/or. It deserves an actual answer, and
there was a third possibility I skipped.

### Hypothesis (c): MNQ has more statistical power, not a better edge

§103.23 established MNQ moves $25.63 per 180-second trade against $10-13 for
the others, on a near-identical fixed cost. It is tempting to conclude a shared
tiny edge would simply be *easier to detect* in MNQ.

```
sym     move$   cost$  move/cost   z obs   z pred   ratio
MNQ     25.63   1.385      18.51    2.12     2.12    1.00
MES     12.86   1.633       7.88    0.55     2.11    0.26
MYM     10.12   1.385       7.31    0.86     2.13    0.40
M2K     10.79   1.385       7.79    0.72     2.15    0.33
```

**It fails on arithmetic.** For a *per-trade* t-statistic the standard
deviation scales with move size along with the mean, so move/cost cancels and
predicted z is essentially equal across instruments at equal n. Observed ratios
are 0.26-0.40, not 1.00. Power does not explain it, and the hypothesis is
discarded rather than left as a comfortable maybe.

### The correlation, measured rather than assumed

I have written ">0.9 correlated" repeatedly tonight without checking it. On
1,344,044 aligned 1-minute returns:

```
           MNQ     MES     MYM     M2K
MNQ      1.000   0.923   0.721   0.692
MES      0.923   1.000   0.897   0.795
MYM      0.721   0.897   1.000   0.781
M2K      0.692   0.795   0.781   1.000
```

**MNQ-MES is 0.923. MNQ-MYM is 0.721 and MNQ-M2K is 0.692** — materially lower
than I have been claiming. The ">0.9" was true for exactly one pair and I
generalised it to three. The argument still holds but is weaker than I stated:
MES is a genuinely tight control for MNQ, MYM and M2K are looser ones.

### The actual answer

```
P(max of 4 INDEPENDENT z-scores > 2.12):
  single-test p                      0.0170
  1 - (1-p)^4                        0.0663
```

The instruments are correlated, so the family-wise p lies between those and
closer to 0.017. That correlation cuts both ways, and the second edge is the
decisive one:

**Correlated instruments sharing a real effect should show it together.
Correlated instruments showing it in exactly one is the signature of noise.**
MES tracks MNQ at 0.923 — an effect worth $3.75 a trade in MNQ (§103.36) cannot
leave MES at +$0.42 unless it is not an effect. The non-replication is not
merely a failure to confirm; given the correlation, it is positive evidence
against.

So the answer to §103.36's question is the second branch, and the reason is not
"three tests, one winner, therefore multiple comparisons" — that alone gives
p ≈ 0.066 and would be arguable. It is that the one winner has a 0.923-correlated
sibling that shows nothing.

### What survives the whole night

```
established, reproduced across instruments:
  the 4/4 rule loses at every hour, every stop, every hold        §103.16/19/23/24
  the entry is indistinguishable from random on 3 of 4            §103.25
  execution is cheaper in the US morning (2 independent sources)  §103.27/29
  $0.61/side, linear in size, confirmed 5x                        §103.15/33
  the machinery: caps, stops, reconcile, veto -- verified live    §103.18/33/34

retracted or failed to replicate:
  ML calibration decay                                            §103.21 -> §103.22
  chop/trend differential                                         §103.35 -> §103.36
  OFI forward content                                             §103.13
  VWAP as a feature                                               §103.12
  "spread does not vary by hour"                                  §103.3  -> §103.27
```

Five things established, five retracted, and the retractions were mine.

---

## 103.38  09:58 CT — the trade cap binding against 14 live signals, which is the strongest machinery test of the run

Health: four processes alive, HANDS_OFF absent, **flat** (0 positions, 0
orders), balance $<REDACTED>, room $1,025.46. 151 cycles, 0 error lines.

### The cap is being exercised, not merely observed

```
total signal cycles in the armed window:   17
orders sent:                                3
signals AFTER the third order:             14
orders sent after the cap:                  0
```

At 09:50 the legs flipped **4/4 down** and stayed there. Fourteen consecutive
cycles produced a live sell decision, sized x1 to x3 by the governor, and
**every one was refused by the trade counter:**

```
09:50:12  15m-1 60m-1 6h-1 1d-1  agree -1.00  ofi -224  -> sell x3   [no order]
09:52:16  15m-1 60m-1 6h-1 1d-1  agree -1.00  ofi -250  -> sell x3   [no order]
09:53:49  15m-1 60m-1 6h-1 1d-1  agree -1.00  ofi -429  -> sell x3   [no order]
09:57:25  15m-1 60m-1 6h-1 1d-1  agree -1.00  ofi +396  -> sell x1   [no order]
                                                    ... 14 in total
```

This is a materially better test than the quiet period that preceded it. For
most of the window the cap was untested because the market was not offering
entries; §103.35 measured today at the 20.5th percentile for alignment and a
1-in-158 day for chop. The last ten minutes offered a sustained, unambiguous
signal — the exact conditions under which a broken counter would have opened
positions — and the bot sent nothing.

Note also that these are the first **short** signals of the armed window. All
three executed trades were long; the rule's long bias (§103.14: 20.3%
long-aligned vs 16.7% short) held for 80 minutes and then reversed. Had the cap
not bound, the session would have taken the opposite side into a genuine
downtrend, and the outcome would have been a draw from the same distribution —
but a very different-looking number, which is worth noting before it becomes
tempting to wonder about it.

### Machinery verification, complete

Across the 90-minute armed run every component was exercised by live
conditions rather than by construction:

```
order path + protective stop    3 fills, stop attached within ~2s each     §103.32/33
reconcile-before-decide         ran on all 151 cycles, no false positives
size cap (--max-lots 1)         governor asked for 5-15, bot sent 1, always
trade counter (--max-trades 3)  refused 14 live signals after the third
hour-indexed stop floor         124 ticks, matching 09:00 ET exactly
stop lifecycle                  placed, never hit, cleared on close, 0 orphans
naked-position guard            0 naked observations across 34 polled seconds
flock single-instance           held for the run, no second armed process
errors                          0
```

The one component not exercised is the governor's **veto** — `may_trade False`
never occurred, because the DLL was 2.7% consumed at worst and consecutive
losses never reached 3. That path is covered by the 27 unit tests including the
two added at §103.17, but it has not run live. It is the only remaining gap in
the machinery verification and it is the one you would least like to discover
by surprise.

Window closes 09:59:41.

---

## 103.39  10:04 CT — POST. The armed run closed, fully reconciled

`bot2 --arm` exited normally at 10:00:30 CT after 157 cycles. `run_session`
followed it out. `depth_recorder` and `shadow_governor` remain up.

```
FINAL   positions 0   orders 0   balance $<REDACTED>   room $1,025.46
        157 cycles   23 signal cycles   3 orders   0 error lines
```

### Every fill on the account today, reconciled to the cent

```
03:15:09  BUY  x1 @ 29,284.25
03:15:25  SELL x1 @ 29,283.75    -1.00     probe
03:36:07  SELL x1 @ 29,278.25
03:36:52  BUY  x1 @ 29,275.75    +5.00     pre-fix bot
03:41:48  SELL x1 @ 29,277.00
03:42:29  BUY  x1 @ 29,275.00    +4.00     pre-fix bot
05:58:29  BUY  x1 @ 29,391.00
06:00:30  SELL x1 @ 29,406.00   +30.00     machinery test (§103.18)
08:38:56  BUY  x1 @ 29,432.75
08:41:57  SELL x1 @ 29,423.25   -19.00     armed 1
08:44:07  BUY  x1 @ 29,422.75
08:47:08  SELL x1 @ 29,434.00   +22.50     armed 2
08:58:04  BUY  x1 @ 29,433.50
09:01:05  SELL x1 @ 29,420.00   -27.00     armed 3

gross +14.50   fees 5.04   commissions 3.50   ALL-IN +5.96
49,019.50 + 5.96 = 49,025.46   -- matches the reported balance exactly
```

Fourteen fills, fourteen at $0.36 + $0.25. **$0.61/side holds without exception
across every size and hour observed.**

### The armed run in isolation

```
-20.22   +21.28   -28.22   =  -$27.16 over 3 trades, mean -$9.053
forecast (§103.19):  mean -$2.99,  P(green) 46.7%,  5th pct -$102.66
session z = -0.40
```

A −0.40 sigma draw. Inside the interval written at 08:19, before any of it
happened. Three trades resolve nothing (§103.20: ~5,000 needed for a $1/trade
effect), and the result would have read identically had it finished green — as
it was, briefly, at +$1.06 after two trades.

Day P&L **+$1.62**: the armed run's −$27.16 offset by the 05:58 machinery test's
+$28.78. DLL 2.7% consumed at worst. The floor was never within $1,000.

### What the run verified, and the one thing it did not

Every component was exercised by live conditions:

```
order path + protective stop     3 fills, stop attached within ~2s, API-verified
reconcile-before-decide          157 cycles, no false positives
size cap                         governor asked 5-15 lots, bot sent 1, every time
trade counter                    refused 14 live sell signals after the third order
hour-indexed stop floor          124 ticks, matching the 09:00 ET table exactly
stop lifecycle                   placed, never hit, cleared on close, 0 orphans
naked-position guard             0 naked observations
flock single-instance            held throughout
HANDS_OFF                        tested armed at 07:58, never needed
errors                           0
```

**Not exercised: the governor's veto.** `may_trade False` never occurred — the
DLL never approached its limit and consecutive losses never reached 3. Covered
by 27 unit tests including the two added at §103.17, never run in anger. That
is the single remaining gap in the machinery and the one most costly to
discover by surprise.

### Two concrete things to do next, in order

1. **Run `depth_recorder` whenever the bot can trade.** §103.28 could only
   measure slippage on 6 of 10 fills because four had no quoted touch within
   two seconds. The slippage constant `SLIP_TICKS_RT = 0.33` underlies every
   net figure in these notes and currently rests on n = 6 with a 95% interval
   of [−1.39, +1.72] ticks. Continuous capture is the cheapest way to close
   that, and costs nothing.

2. **Force the veto path once, deliberately, in shadow.** Set a synthetic
   `day_pnl` at the DLL and confirm the live loop stands down rather than
   trusting the unit test. Ten minutes of work against the only unverified
   safety component.

Neither is research. Both are the difference between a system that has been
argued to be safe and one that has been observed to be.

---

## 103.40  10:21 CT — the veto path exercised live, closing the last machinery gap

§103.39 flagged the governor's veto as the only component never run in anger.
Forced in the **live loop**, against real market data, twice:

```
A  day_pnl = -DLL          3 cycles -> "governor veto" on every one, 0 trades
B  consec_losses = max     3 cycles -> "governor veto" on every one, 0 trades
```

The reason string is the proof. At `agree +0.00` an unvetoed loop prints
`timeframes disagree`; the vetoed loop prints `governor veto`, which means
`decide()` returned before reaching the agreement check, exactly as written.

And the case that actually matters — a vetoed governor facing maximum
conviction:

```
governor state              signal    side  lots  why
healthy                     4/4 up     buy     5  all four timeframes...
healthy                   4/4 down    sell     5  all four timeframes...
day_pnl = -DLL              4/4 up    None     0  governor veto
day_pnl = -DLL            4/4 down    None     0  governor veto
consec = max_losses         4/4 up    None     0  governor veto
consec = max_losses       4/4 down    None     0  governor veto
day_pnl = -99% DLL          4/4 up    None     0  governor veto
day_pnl = -99% DLL        4/4 down    None     0  governor veto
```

A healthy governor sizes the signal at 5 lots in both directions; **every
vetoed state returns `side=None, lots=0` at maximum conviction, both
directions.** The send gate (`if a.arm and d["side"] and ...`) is separately
proven by today's 154 live cycles in which `side` was None and no order was
sent.

Machinery verification is now complete. Every component — order path,
protective stop, reconcile, size cap, trade counter, stop floor, stop
lifecycle, naked guard, flock, HANDS_OFF, and the veto — has been exercised
against live market data rather than argued from unit tests alone.

---

## 103.41  10:35 CT — the spread regime is very predictable and that is worth nothing

Health: `shadow_governor` alive. **`depth_recorder` pid 72142 exited** — but a
second recorder (pid 55194, started 06:25) was still running and writing
`depth_20260915_0625.jsonl` continuously, so no capture was lost. I restarted a
recorder before noticing that and briefly had **two** running; killed my
duplicate (84339) and left the incumbent. The pid I had been reporting as "the
recorder" for eight hours was not the only one, which means the health line in
every tick since 02:00 was checking a process that mattered less than I
implied.

### The test

The only finding that reproduced tonight was the spread regime (§103.27/29).
The question that follows is whether it is predictable beyond the clock, since
a clock is free. Label: **will the next 30 seconds average ≤ 1.5 ticks**, base
rate 0.173, features ending at t and label starting at t+1s, crossed snapshots
excluded, 70/30 time split, 232,000 samples.

```
1. clock only (hour sin/cos)                 AUC 0.7802
2. CURRENT SPREAD ALONE                      AUC 0.7336
3. clock + current spread                    AUC 0.8294
4. + spread history (10s/60s/300s)           AUC 0.8868
5. + OFI / book size / event rate            AUC 0.9010

shuffled-feature control adds               -0.0011   (no leak)
```

**AUC 0.90.** In isolation that is by a wide margin the strongest predictive
number this project has produced — the directional models never cleared 0.52.

### And it is worth nothing

The decomposition says why:

```
clock alone                                   0.7802
current spread beyond clock                  +0.0492
spread history beyond current spread         +0.0574
everything NON-spread (OFI, size, events)    +0.0142
```

**87% of the achievable signal is "what time is it" plus "what has the spread
been doing."** Both are known to every participant for free, and neither is a
forecast in any useful sense — it is a persistent, clock-driven process being
described accurately. The genuinely new information in the order book adds
**+0.014 AUC**, which is the same order as the directional noise this project
has been discarding all night.

This is the clean counterexample to a habit worth naming: a high AUC is not
evidence of anything by itself. **AUC 0.90 on a persistent process is a weaker
result than AUC 0.52 on an unpredictable one**, because the baseline is what
matters and the baseline here is 0.78 before any modelling.

### What would actually be worth testing

Predicting the spread does not make money. Earning it does, and that requires
knowing when a passive quote gets filled by someone who is *right* — adverse
selection — which is a trade-level question. The capture is 1 Hz aggregates
with no trade direction, so it cannot answer it. That is a data limitation, not
a negative result, and it is the same gap §103.13 hit on sub-second structure.

The honest state of the execution thread: the spread's shape is established and
reproduced, its predictability is established and uninformative, and the
question that would matter needs data the recorder does not currently keep.

**Health-check footnote.** Immediately after writing the above, a
`pgrep -f "depth_recorder.py\|shadow_governor"` returned **0 processes** while
both were demonstrably alive — `ps -o pid= -p 55194 56922` listed them and the
capture file grew 4,526 bytes over the following 20 seconds. The escaped
alternation in the pgrep pattern did not match; the tool reported absence where
there was none.

Every health line in tonight's ticks used `ps -o pid= -p <pid>`, which is exact
and was not affected. But the near-miss is the same shape as §103.20's filter
bug and §103.14's window origin: **a check that runs cleanly and answers a
different question than the one asked.** Three times tonight, and each time the
failure mode was silent. Process liveness gets asserted from `ps` against known
pids, never from a pattern match.

---

## 103.42  10:55 CT — the assist tool, and OTE/iFVG measured against its bar

Built at the user's direction: a macro-triggered readout that supplies
calibrated TP/SL and the hit rate the fee schedule demands, leaving direction
to the human. Files: `qc_daemon.py` (resident, read-only, 2s snapshots) and
`qc.py` (the macro target, 36ms, no network).

### The calibration it rests on

```
MAE/vol and MFE/vol, 3-min hold, sd of last 15 1-min returns as vol:
          MAE/vol   MFE/vol   stable across all 5 vol quintiles?
MNQ         1.10      1.10     yes
MES         1.07      1.07     yes
MYM         0.98      0.98     yes
M2K         1.01      1.01     yes
```

**MAE p50 equals MFE p50 exactly, every bucket, every instrument.** The market
travels the same distance for you as against you. That is the no-edge result
restated as geometry, and it is why the tool quotes symmetric brackets: any
asymmetry has to be supplied by the trader.

### The bar, and why it is the useful number

For a symmetric bracket of k ticks, the edge cost demands is exactly

```
required edge (probability points) = cost / (2k)
```

so a wider bracket needs less edge — but resolves less often inside the hold:

```
bracket   k ticks   P(resolve in 3min)   req edge   need hit%
  0.50x       5.9        99.7%            23.4pp      73.4%
  1.00x      11.9        91.5%            11.7pp      61.7%
  2.00x      23.7        49.6%             5.8pp      55.8%
  4.00x      47.4        10.2%             2.9pp      52.9%
```

A bracket too wide to be reached is decorative; one tight enough to resolve
demands an edge nobody has. That tension is the whole design problem and the
tool now prints both sides of it live.

### OTE and iFVG, tested against that bar

Two errors of mine had to be cleared first, and both are worth recording.

**Strawman.** The naive OTE zone entry fired 130,826 times — 9% of all bars —
because it re-fires every bar price sits in the band, which in a real decline
means buying all the way down. Corrected to one entry per leg, killzone only,
impulse at least 2x vol: 4.55 signals/day.

**Look-ahead, and this time it made the result look WORSE.** My swing pivot was
`h[i] == max(h[i-P:i+P+1])`, which reads three bars into the future. It
identified true local tops, so entering longs on a retracement from a
future-confirmed top systematically bought right before declines. It produced
**19-37% hit rates** that looked like a spectacular inverse edge. Confirming
pivots P bars late instead:

```
                                  before fix   after fix
OTE, no confirmation                 37.20%      49.99%
OTE + 1-bar turn                     20.42%      52.20%
OTE + 2-bar turn & reclaim           19.01%      52.43%
NULL random, same killzone                       49.32%
```

§103.35's look-ahead inflated a result; this one deflated one. **The direction
of the distortion is not diagnostic — only the causality audit is.**

### What actually carries it

```
OTE zone + 1-bar turn        52.20%  (n=  2,907)
1-bar turn ANYWHERE          51.99%  (n= 46,209)
1-bar turn + leg direction   51.88%  (n= 25,481)
```

**The Fibonacci band contributes 0.21pp.** The turn contributes +2.67pp over
the null and does so on n=46,209 with a ±0.47 interval. The zone is decoration;
short-horizon momentum continuation is the effect.

iFVG, tested the same way: **48.11% ±0.81**, below the 49.32% null. It adds
nothing and is marginally worse than random.

### And it reproduces — the first thing tonight that does

```
1.0x bracket, killzone, hit% ±0.47
MNQ 51.99    MES 50.75    MYM 50.68    M2K 50.89
```

All four significantly above 50. After §103.22, §103.25 and §103.36 each
produced an MNQ-only positive that died on replication, this one survives it.

**It still does not pay**, and the reason is precise:

```
MNQ  1.0x  hit 51.99  need 54.07  short 2.08pp
MNQ  2.0x  hit 50.48  need 52.04  short 1.56pp
MNQ  3.0x  hit 50.39  need 51.36  short 0.97pp
MES  3.0x  hit 49.93  need 53.26  short 3.33pp
```

Widening lowers the bar — required edge is cost/(2k) — but the edge decays
faster than the bar falls, because the momentum does not persist to a wider
target. Best case in the whole table is MNQ at 3.0x, still **0.97pp short**.

### The bounds answer

The habits have validity, bounded as follows:

```
OTE zone as a location            no measurable value (+0.21pp, inside noise)
the turn/confirmation it wraps    REAL, +2.67pp, reproduces on 4 instruments
iFVG                              no value (-1.2pp vs null)
sufficient to pay retail cost     NO, by 0.97-3.33pp depending on instrument
```

The practitioners are not hallucinating a pattern — there is a real
short-horizon continuation effect and their confirmation step captures it. They
are wrong about *where* it comes from (the level, not the turn) and about
whether it clears the fee schedule. At member fees rather than retail the gap
closes; at retail it does not.

---

## 103.43  11:00 CT — the turn effect has a 60-second half-life, and R:R is geometrically empty

Health: depth_recorder, shadow_governor, qc_daemon alive. Flat, $<REDACTED>.

### §103.42's finding does not survive an entry delay

The turn is defined on CLOSE prices, and closes alternate between bid and ask.
A down-close then up-close can be the tape hitting the other side of a static
book rather than a directional move. The discriminator is entry delay —
microstructure dies immediately, momentum decays over a horizon.

```
MNQ (1.0x bracket, killzone)          hit%    null%   edge vs null
  entry at next open                 51.99    49.32      +2.67pp
  entry +2 bars                      49.25    49.94      -0.68pp
  entry +3 bars                      49.90    50.03      -0.13pp
  entry +5 bars                      50.10    50.62      -0.51pp

MES
  entry at next open                 50.75    49.99      +0.76pp
  entry +2 bars                      49.33    50.12      -0.78pp
```

**The entire effect lives in one bar and is gone by the next.** Sixty seconds.
That is the microstructure signature, not momentum, and it means §103.42's
"+2.67pp, reproduces on four instruments" needs the qualifier that makes it
useless: it is capturable only by being filled at the very next open, with zero
latency, and it is still 2.08pp short of what cost demands even then.

Four MNQ-only results died on cross-instrument replication tonight. This one
replicated and died on a latency check instead. The failure modes are
different; the conclusion is the same.

### The literature, retrieved

A background agent could not use WebSearch either (same 200/200 session cap)
and worked through direct fetches and the OpenAlex/Semantic Scholar APIs.
Findings that bear on tonight:

- **Marshall, Cahan & Cahan (J. Empirical Finance, 2008)**, verbatim: *"We
  find, using two bootstrap methodologies, that none of the 7,846 popular
  technical trading rules we test are profitable after data snooping bias is
  taken into account."* 5-minute SPDR data, 2002-2003. That is the same
  conclusion this project reached independently, on a different instrument,
  twenty-four years later, with a fraction of the rule count.
- **Osler (J. Finance, 2003)**: in actual FX dealer order books, take-profit
  orders cluster *at* round numbers and stop-loss orders cluster *just beyond*
  them. This is the one practitioner claim with a real mechanism behind it, and
  its implication is the opposite of the folklore: **do not put your stop at
  the round number**, because that is where everyone else's sits.
- **No study exists** testing the PDH/PDL/ONH/ONL/VWAP/VAH/VAL/POC stack on
  index futures. The retail base-rate content (edgeful's NQ stats) uses 60-127
  day samples with no significance testing, no cost accounting, and no
  multiple-testing control.
- "Key values" is not a defined term. "Key levels" is an umbrella whose
  membership depends on whether the speaker comes from a Market Profile or a
  session/pivot tradition; the two canonical published lists share only
  ONH/ONL/PDH/PDL and disagree on everything else.

### R:R does not change the requirement. Only total width does.

The stated goal is bigger wins per entry with larger size. The geometry says
that is not a lever:

```
    TP    SL    R:R   TP+SL  base hit%  need hit%  req edge
    30    30   1.00      60      50.0%      54.6%    4.62pp
    60    60   1.00     120      50.0%      52.3%    2.31pp
    90    30   3.00     120      25.0%      27.3%    2.31pp
    30    90   0.33     120      75.0%      77.3%    2.31pp
   120    40   3.00     160      25.0%      26.7%    1.73pp
    80    80   1.00     160      50.0%      51.7%    1.73pp
```

**Every row with the same TP+SL demands the same edge, whatever the R:R.**
90/30, 30/90 and 60/60 all need 2.31pp. A 3:1 payoff buys a 25% base rate;
the ratio moves the required hit rate and the payoff in exact compensation.
Chasing "bigger wins" by widening the target alone does nothing the sum does
not already describe.

And size cancels outright: N lots at bracket k needs `cost*N / (2k*N)` =
`cost/(2k)`. **Identical.** Size scales P&L and the dollar edge requirement
together; it cannot turn a negative expectancy positive. What it does change is
variance, and therefore the probability of hitting the floor first — which is
§103.26's territory, not profitability's.

### The only term that is actually attackable

```
required edge = cost / (TP + SL)
```

Two levers, and only one is ours. Widening `TP+SL` lowers the bar but §103.42
showed the edge decays faster than the bar falls. That leaves `cost`, which is
$1.385 round turn: $1.22 in fees and commissions plus $0.165 of measured
slippage. At member rather than retail fees the numerator falls by roughly two
thirds and every bar in the table above falls with it.

That is not a strategy finding. It is the finding: after nine hours, four
instruments, and every rule family tested, the binding constraint is the fee
schedule and not the market.

---

## 103.44  11:15 CT — the steelman: what a tiered system would need, and what the Combine population actually looks like

Health: three processes alive, flat, $<REDACTED>.

### What my tests cannot rule out

Every measurement tonight scored the **mean** edge of a rule across all its
instances. If edge is heterogeneous — some instances +5pp, some −5pp, mean
zero — a grader that identifies the good ones works while the mean stays flat.
**Measuring a mean says nothing about whether the tails are separable.** That
is the strongest available steelman for a tiered S+/A+/B+ system and nothing in
§103.16-103.43 refutes it.

What weakens it: every conditioner I could actually construct (chop/trend
§103.35-36, model confidence §103.11/21/22, volatility regime, hour, instrument)
either failed cross-instrument replication or turned out to be look-ahead. The
hypothesis survives; every attempt to instantiate it did not.

### The tier geometry is coherent

If grades map to bracket width — best setups get the widest brackets — the
arithmetic works in the trader's favour, because required edge is cost/(TP+SL):

```
vol 34 ticks (a live high-vol morning)
tier   bracket   TP+SL   need edge   need hit%
B+         34t      68      4.07pp      54.07%
A+         68t     136      2.04pp      52.04%
S+        102t     204      1.36pp      51.36%

vol 12 ticks (the all-day median)
B+         12t      24     11.54pp      61.54%
A+         24t      48      5.77pp      55.77%
S+         36t      72      3.85pp      53.85%
```

**S+ on a high-volatility morning needs only 1.36pp.** That is not a fantastical
number — it is half of what the (microstructure-contaminated) turn effect
showed. A tier that fires once a day at +5pp on a 102-tick bracket earns
$5.10/day/lot; twenty days at ten lots is **$1,020**, which is a Combine pass.

So the structure is not incoherent. It requires the grader to be real, and it
requires the grade to be assignable before entry — the constraint that killed
two findings tonight.

### What the Combine population looks like, simulated

$50k start, $48k ratcheting floor, $53k target, $1,000 daily halt, 20k runs
per archetype, capped at 40 days.

```
ZERO EDGE                          pass    bust    open   days  trades
1.  minimal    1 lot, 12t          0.0%    0.0%  100.0%   40.0    540
1b. minimal    1 lot, 34t          0.0%    0.1%   99.9%   40.0    540
3.  consistent 5 lots, 34t         0.2%   89.6%   10.2%    6.3    269
3b. consistent 10 lots, 34t        4.3%   94.8%    0.9%    2.4    133
3c. consistent 15 lots, 34t       10.4%   89.6%    0.0%    1.9     76
2.  bold       25 lots, 60t       33.2%   66.8%    0.0%    1.8     14
2b. bold       40 lots, 100t      33.2%   66.8%    0.0%    1.0      2
```

**One in three passes with zero skill by betting big.** The fair ceiling from a
fresh $50k is room/(room+need) = 2000/5000 = 40%, and bold play reaches 33.2%
of it. That is the answer to "what do the pass-Topstep funds look like": a third
of the bold cohort are indistinguishable from skilled, and they got there in
under two days.

The user's three failure modes, priced:

1. **Too minimal** — does not lose, does not win. 1 lot never resolves: 100%
   still open after 40 days and 540 trades. It is not a losing strategy, it is
   a *non-strategy*; the account dies of timeout or attrition, not drawdown.
2. **Big hedges** — 66.8% bust, but in 1-2 days and with the highest pass rate
   of any archetype. This is the least stupid of the three if you have no edge.
3. **Consistent 5-15 lots** — 89.6-94.8% bust, 76-269 trades, 2-6 days. The
   user's "death by a thousand cuts" is exactly right and it is the **worst**
   cell in the table: it has bold play's bust rate with minimal play's pass
   rate.

### The finding that matters: sizing is a bet on whether you have an edge

Same archetypes, given a genuine +3pp edge:

```
WITH +3pp EDGE                     pass    bust     improvement
3.  consistent 5 lots, 34t         5.0%   47.4%     0.2% -> 5.0%   (25x)
3b. consistent 10 lots, 34t       23.5%   71.1%     4.3% -> 23.5%  (5.5x)
3c. consistent 15 lots, 34t       30.4%   69.5%    10.4% -> 30.4%  (2.9x)
2.  bold       25 lots, 60t       44.1%   55.9%    33.2% -> 44.1%  (1.3x)
```

**Bold play converts luck into pass probability efficiently and wastes edge.
Moderate size converts edge into pass probability and wastes luck.** A +3pp edge
multiplies the 5-lot pass rate 25-fold and the bold pass rate 1.3-fold.

So the sizing choice is not a risk preference. It is a **wager on whether you
have an edge at all**:

```
if you have no edge     -> bold is correct     (33% vs 0-10%)
if you have a real edge -> moderate is correct (edge compounds, 25x)
if you are unsure       -> moderate is the worst cell in the table
```

Mode 3 is the most common failure precisely because it is what a person does
when they *believe* they have an edge and do not. It is the correct strategy
conditional on a premise that is usually false, which is a much more interesting
failure than recklessness.

And it is why `qc.py`'s log matters more than its readout: **the sizing decision
is downstream of a measurement nobody has made.**

---

## 103.45  11:02 CT — the measurement instrument, built and validated

Health: depth_recorder, shadow_governor, qc_daemon alive. Flat, $<REDACTED>.

§103.44 reduced everything to one unmeasured quantity: **is a human read worth
~3pp over the geometric base rate?** A +3pp edge multiplies the 5-lot pass rate
25-fold; without it, moderate size is the worst cell on the board. The number
has never been measured, and `qc.py --log` required the trader to remember a
command mid-trade, which is not a measurement design — it is a hope.

The log had **zero entries**, which is the expected outcome of that design.

### Replaced with something that needs nothing remembered

`qc_watch.py` — resident, read-only, places nothing. Polls `Trade/search` every
5s, detects each new fill, and joins it to the market conditions at the instant
it printed (volatility, expected excursion, volume vs the minute-of-day norm)
from a 400-deep ring of daemon snapshots. Fills more than 30s from any snapshot
are logged with `cond: null` rather than a guessed join.

Seeded with today's 16 existing fills so only future trades are recorded.

### `qc_score.py`, and its validation

Pairs fills into round turns and scores the sample. Validated against today's
known fills — it reconstructed all seven round turns and every net figure
matches the independent reconciliation in §103.39:

```
  time        side  sz      entry       exit    gross   cost      net
  03:15:09     BUY   1  29,284.25  29,283.75    -1.00   1.22    -2.22
  03:36:07    SELL   1  29,278.25  29,275.75    +5.00   1.22    +3.78
  03:41:48    SELL   1  29,277.00  29,275.00    +4.00   1.22    +2.78
  05:58:29     BUY   1  29,391.00  29,406.00   +30.00   1.22   +28.78
  08:38:56     BUY   1  29,432.75  29,423.25   -19.00   1.22   -20.22
  08:44:07     BUY   1  29,422.75  29,434.00   +22.50   1.22   +21.28
  08:58:04     BUY   1  29,433.50  29,420.00   -27.00   1.22   -28.22

  hit rate 57.1%   mean net $+0.851/trade   sd $20.45
  95% CI [$-14.30, $+16.00]   excludes zero: NO
  to resolve $1.00/trade at 95%: ~1,605 round turns (1,598 more)
```

**57.1% and +$0.851/trade, and the tool refuses to call it anything.** That is
deliberate: the scorer prints `NOT ESTABLISHED` with the required n until the
interval excludes the null. Today's seven trades would otherwise read as a 57%
win rate and a positive expectancy, which is exactly the inference this project
spent nine hours learning not to make.

Note the sample-size demand is lower than §103.20's ~5,000 because today's sd
happened to be $20.45 rather than the armed window's $36.13. The requirement
scales with the square of realised volatility, so **a quiet regime makes your
own skill measurable faster** — which is the only sense in which low volatility
helps a trader here.

### Three processes now constitute the instrument

```
qc_daemon.py   2s market snapshots -> results/quickcall.json
qc_watch.py    auto-logs every fill with conditions -> results/qc_trades.jsonl
qc_score.py    on demand: round turns, hit rate, CI, n required
qc.py          the macro readout (36ms, unchanged)
```

All read-only. None can place an order. The bot is not involved; this measures
the human, which is the one experiment the project has never run.

---

## 103.46  11:06 CT — the sizing crossover is ~6pp, and it is not the break-even edge

Health: four processes alive, flat, $<REDACTED>, no new fills logged.

§103.44 used "+3pp" to illustrate what an edge does. I chose that number. The
decision actually turns on the **crossover** — the true edge at which moderate
sizing overtakes bold for P(pass) — which had never been computed.

```
FRESH $50k combine, target 53,000, 12k runs per cell
  edge     5 lots   10 lots   15 lots   25 bold   40 bold
   0pp       0.2%      4.5%     10.5%     33.6%     33.7%*
   1pp       0.6%      8.3%     15.0%     37.2%*    35.1%
   2pp       1.6%     13.7%     21.5%     40.7%*    36.4%
   3pp       3.5%     22.1%     29.5%     44.4%*    37.8%
   5pp      16.0%     46.8%     48.7%     51.8%*    40.6%
   7pp      42.1%     73.0%*    67.8%     59.2%     43.5%
  10pp      85.0%     94.0%*    87.0%     69.9%     47.6%
  15pp     100.0%*    99.6%     97.7%     83.1%     54.9%

CURRENT account (room $1,025 rather than $2,000)
   0pp       0.0%      1.4%      4.2%     19.6%     25.5%*
   3pp       0.7%     10.0%     14.6%     28.1%     30.3%*
   5pp       5.3%     26.8%     28.1%     34.3%*    33.6%
   7pp      20.4%     49.9%*    44.4%     40.9%     36.9%
```

**The crossover sits between 5pp and 7pp.** Below roughly 6pp of real edge,
betting big has the higher pass probability — on a fresh account and on this
one. Above it, moderate size wins and wins decisively.

### The part that is counterintuitive and matters

Break-even edge, the point where a trade stops losing money:

```
 34t bracket   4.07pp
 60t bracket   2.31pp
100t bracket   1.39pp
```

So a trader with **4.5pp on a 34-tick bracket is genuinely profitable** — and
should still bet big, because at 5pp bold play still leads 51.8% to 48.7%.

Profitability and passing are different objectives and they disagree over a
real range. The Combine is a race to +$3,975 against a floor, not a compounding
game; marginal per-trade profit does not outrun variance to the target fast
enough. **There is a band — roughly 4pp to 6pp — where a trader is making money
and should still be sizing like someone who is not.**

### What this does to the earlier framing

§103.44 said the sizing choice is a wager on whether you have an edge. That was
right in direction and too generous in magnitude. The honest version:

```
edge < ~6pp   -> bold is correct, including for profitable traders
edge > ~6pp   -> moderate is correct, by a wide margin
5 lots        -> never optimal until ~15pp
```

Best measured anywhere tonight was +2.67pp, and it was microstructure that died
within one bar (§103.43). **Nothing observed in this project comes within half
the crossover.** The user's failure mode 3 — consistent 5-15 lots — requires
7pp or better to be the right call, which is roughly three times the largest
effect ever measured here.

That does not mean it is unreachable. It means the sizing decision should not
be made on the assumption that it has been reached, and `qc_score.py` now
exists to say when it has.

---

## 103.47  11:10 CT — the ledger: what was mapped, what measured to zero, what remains

```
quantity                    status         value
volatility shape (MAE/vol)  MAPPED         1.0-1.10, 4 instruments x 5 quintiles     §103.42
spread regime by hour       MAPPED         1-tick share 1.0% -> 43.5%, 2 sources     §103.27/29
cost structure              MAPPED         $0.61/side, linear, 5 confirmations       §103.15/33
bracket geometry            MAPPED         P(TP first) = S/(S+T), 4 decimals         research/87-geometry-is-frequency.md
pass/fail decision surface  MAPPED         crossover ~6pp, bold optimal below        §103.46
required edge               MAPPED         = cost/(TP+SL), exact, R:R-invariant      §103.43
alignment / trend rules     MEASURED ~0    4 instruments, 40k trades, t -2.1..-9.8   §103.23
OTE / iFVG                  MEASURED ~0    +0.21pp zone; iFVG below null             §103.42
OFI forward content         MEASURED ~0    rotation null z +0.92, p 0.17             §103.13
VWAP as a feature           MEASURED ~0    same as a moving average, p 0.889         §103.12
ML on 33 features           MEASURED ~0    AUC +0.016, net negative every bucket     §103.11/22
short-horizon momentum      MEASURED, DIES +2.67pp, gone within 60 seconds           §103.43
the trader's own edge       UNMEASURED     n = 0                                     §103.45
```

**Six quantities mapped. Six measured and found at or near zero. One unmeasured,
and it is the only one that is about a person rather than the market.**

### "Unmappable" is the wrong conclusion

Everything in the top block is a successful map, several of them stable across
four instruments and 1.4M bars. What resisted is **one** thing — direction at
1-60 minute horizons — and it did not resist mapping. It was mapped, to
approximately zero, with intervals of ±0.47pp. A precise null is a result, not
an absence of one.

### "More parameters" is the wrong diagnosis

That was tried: 33 features, gradient boosting, purged walk-forward with
embargo, regime segmentation, four instruments. Adding parameters is what the
pipeline *is*. It produced AUC 0.5165 against a 0.4997 shuffled control — a
real ordering signal — and negative net dollars at every confidence bucket
(§103.11). §103.12 then showed AUC rising while net fell, which is the specific
warning that more features will not fix this: the objective being improved is
not the objective that pays.

What might genuinely help is **different data, not more of the same**:

```
trade-level tape with direction   we have 1Hz aggregates, no trade side (§103.13)
L2 depth beyond the touch         not captured
cross-asset (rates, dollar, VIX)  never tested
positioning / flow                not available at retail
```

Those are unmeasured, not disproven. Every one is a different sentence from
"the market is unmappable."

### So: luck or discernment?

For the specific game of passing this account with no edge, the answer is
settled and it is not "blind guess" in a dismissive sense — it is a **33% bet**
from a fresh $50k under bold play (§103.44), against a fair ceiling of 40%. That
is a real, quantified option with a known price, not a shrug.

For discernment, the answer is genuinely unknown for this trader and the bar is
now exact: **~4pp to break even on a 34-tick bracket, ~6pp before consistency
beats gambling.** Published work on discretionary day traders puts most people
below zero, but that is a population statistic and it is not a measurement of
one person.

The project's conclusion is narrower and stronger than "the market is random":

> Direction at 1-60 minutes, from price and L1 book data, at retail cost, on
> micro index futures, does not clear its fee schedule. Everything else about
> this market that was tested turned out to be stable, measurable, and about
> execution rather than prediction.

---

## 103.48  11:20 CT — cross-asset tested, then clean shutdown

### Cross-asset: the last item on §103.47's list I had data for

**H1 lead-lag.** Contemporaneous MNQ-MES correlation is 0.923, which is
simultaneous and not predictive. Strictly forward, A's past k-minute return
against B's next h minutes, with a rotation null:

```
pair          k   h     corr   null sd       z
MES->MNQ      1   1  +0.0014    0.0007   +2.13
MES->MNQ      5   5  -0.0045    0.0018   -2.57
MES->MNQ     15  15  +0.0002    0.0029   +0.18
MNQ->MES      5   5  -0.0035    0.0017   -2.12
MYM->MNQ      5   5  -0.0041    0.0018   -2.05
M2K->MNQ      5   5  -0.0017    0.0019   -1.29
```

Correlations at the third and fourth decimal. The z-scores reach ±2.5 only
because the null sd is tiny at n > 1M; the effect sizes are ~0.004, which
is economically nothing. Note the 5-minute lags are consistently **negative**
across every pair — mild mean reversion, not a lead. No instrument leads
another in a way worth trading.

**H2 divergence reversion.** Residual of MNQ on MES, beta 1.257, residual sd
2.45 bps. Fading the 60-minute z-score, forward 30 minutes:

```
|z| bucket          n    fwd 30m residual (bps)
0.0-0.5       613,631            +0.06
0.5-1.0       435,087            +0.13
1.0-1.5       210,280            +0.14
1.5-2.0        60,711            +0.29
2.0+           24,304            -2.96
```

The fade earns 0.06-0.29 bps at moderate divergence and **loses 2.96 bps at the
extreme** — exactly where a pairs trader would size up. Divergence at |z| > 2 is
information, not noise, and it continues rather than reverting.

The hurdle: a 1-lot MNQ/MES pair pays **two** round turns, $2.72, and MNQ moves
about $5.86 per basis point, so the fade must average **0.46 bps** to break even.
Best bucket is 0.29 bps and the extreme bucket is −2.96. Cross-asset is a null,
and it fails in the worst possible place.

### Shutdown, clean

```
account            0 positions, 0 open orders, $<REDACTED>, room $1,025.46
cron 8c8da147      cancelled
qc_watch           stopped        qc_daemon        stopped
shadow_governor    stopped        depth_recorder   stopped
bot2 / run_session none running
BOT_DISARMED       present (old bot.py stays disarmed)
```

Nothing is running, nothing can place an order, and the account is flat with
$1,025.46 of room. Data preserved: depth captures, research/103-the-live-session.md at 3,643 lines,
minute profile, and the four qc_* tools ready to restart.

To resume the measurement instrument:

```
nohup .venv/bin/python -u qc_daemon.py > logs/qc_daemon.log 2>&1 &
nohup .venv/bin/python -u qc_watch.py  > logs/qc_watch.log  2>&1 &
.venv/bin/python qc.py          # the macro readout
.venv/bin/python qc_score.py    # the measurement
```

---

## 103.49  11:40 CT — pre-test for the CV / inpainting proposal

Proposal: render candles as images, train a model to fill in the second half of
a window, evaluate on whether the continuation actually hits TP or SL.

### Why a pre-test settles it cheaply

A chart image is a **lossy re-encoding** of OHLCV — it discards numeric
precision and adds artefacts (axis auto-scaling, pixel quantisation). Its
information content is a subset of the raw window it renders. So: give a model
the raw window losslessly and ask the same question. If that fails, the image
version starts from strictly less.

```
60-bar OHLCV window, per-window normalised (exactly what a chart's auto-scale
does), 300 features, killzone entries, purged walk-forward, 5 folds
29,434 resolved samples, base P(TP first) 0.5036

real labels       AUC 0.5062   accuracy 50.76%
shuffled control  AUC 0.4977   accuracy 50.04%
edge over control            +0.0085 AUC

break-even at a 1.0x bracket needs ~54%.  Observed 50.76%.  Short by 3.2pp.
```

### What this does and does not establish

**Does**: at 1-3 minute horizons on MNQ, the information a candle chart displays
does not support a bracket decision. 300 lossless features extract 0.8 AUC
points over a shuffled control and 0.7pp of accuracy over the base rate.

**Does not**: rule out a different inductive bias finding structure a GBM
misses. That is a real phenomenon — it is why CNNs beat MLPs on images. The
information-theoretic argument bounds the *input*, not the *extractor*. This is
strong evidence, not proof.

It is also horizon-specific. I recall published work (Jiang, Kelly & Xiu,
"(Re-)Imag(in)ing Price Trends") training CNNs on price charts and finding
predictability — in **equity cross-sections at daily-to-monthly horizons**, not
one instrument at three minutes. That difference is the whole question, and I
have not verified the citation.

### The part of the proposal that is better than it looks

"Fill in the blanks" produces a **distribution over continuations**, not a point
prediction. That is the right object: what the account needs is P(TP before SL),
and a generative model supplies it by Monte Carlo over sampled paths. Strictly
more useful than a direction call, and it plugs straight into the geometry.

The honest prediction of what it would learn: the martingale. It would output
P(TP before SL) ≈ S/(S+T), because that is what 1.4M bars say. The value would
lie entirely in detecting when it *deviates* — which is §103.44's heterogeneity
question, the one thing this project cannot rule out.

### The risk that outweighs the upside

A generative model produces continuations that look plausible. **Plausibility
and accuracy are unrelated here**, and a display that flashes confident-looking
forecasts would manufacture conviction at a measured 50.8% hit rate.

This project has spent nine hours and 3,700 lines documenting exactly one
failure mode: a number that looked like signal and was not. A visual interface
on an unvalidated model is a machine for producing that failure at speed, with
the persuasiveness of an image rather than a t-statistic. §103.45's instrument
was deliberately built to refuse to report an edge until the interval excludes
the null; a prediction display would invert that.

**Build order matters: validate, then visualise. Not the reverse.**

### What would make it worth building

```
1. a horizon where the literature suggests signal exists (daily+, cross-section)
   -- a different game than a 3-minute Combine bracket
2. data an image can encode that the numbers here cannot: L2 depth ladders,
   cross-asset panels, order-flow heatmaps (§103.47's unmeasured list)
3. evaluation on P(TP before SL) calibration vs S/(S+T), never on
   reconstruction loss -- the user already stated this correctly
```

On the current evidence the answer for 1-3 minute MNQ brackets is no, by
3.2 percentage points.

---

## 103.50  11:50 CT — translation invariance hurts; adaptive ensembles have a ceiling at chance

### The CNN argument, tested on its own terms

§103.49 bounded the *input* information (an image is a lossy subset of the raw
window) but not the *extractor*. The real argument for rendering is that
convolution learns "this shape, anywhere" while a GBM on flattened features
must learn position-specific weights. Tested with bag-of-patterns (SAX), the
classic encoding with exactly that invariance — same samples, same folds, same
classifier, only the representation differs:

```
representation                         AUC      acc   vs shuffled
position-wise (flattened OHLC)      0.5090   51.10%     +0.0100
TRANSLATION-INVARIANT (SAX bag)     0.4952   49.95%     -0.0042
both concatenated                   0.5096   50.60%     +0.0077
```

**Discarding position makes it worse**, and the invariant representation falls
below its own shuffled control. The specific inductive bias a CNN supplies
costs rather than helps here: *where* in the window something happened carries
what little information exists, and a translation-invariant model throws
exactly that away.

### Many tools, reweighted as the tape moves

18 indicator signals (momentum x5, RSI-style x3, Bollinger x2, MACD x3, range
position x2, volume-weighted momentum x2, acceleration), each voting a
direction, scored on a 1.0x-vol bracket. Four comparators:

```
method                                hit%        n
EQUAL (static equal weight)          50.19   28,510
ADAPTIVE (hourly trailing hit rate)  49.94   29,195
HEDGE (exponential weights)          50.07   29,229
ORACLE best single, HINDSIGHT        50.40   29,229
RANDOM                               50.00   29,229

break-even at a 1.0x bracket: ~54%
```

**The oracle is the finding.** Choosing the single best signal with perfect
hindsight — a bound no online scheme can exceed — reaches 50.40%. Adaptive
reweighting is not failing because the algorithm is weak; HEDGE has a proven
regret bound and it lands at 50.07%. The ceiling is at chance.

Note also that ADAPTIVE (49.94%) underperforms EQUAL (50.19%). Reweighting on
trailing hit rate chases noise, which is the predicted failure and the reason
online learning needs a real signal to be worth its variance.

And EQUAL across all 18 (50.19%) does not beat the best single (50.40%), so
there is no complementarity to exploit either — the signals are not independent
bets with a shared small positive mean, which is the premise
`ensemble_lab.py`'s sqrt(k) argument required.

### What this closes

```
static confluence        ensemble_lab.py, earlier
adaptive reweighting     this section -- worse than static
online learning (Hedge)  this section -- at chance
best-in-hindsight        50.40%, 3.6pp under break-even
translation invariance   negative, below its own control
CV / inpainting          §103.49, 3.2pp under break-even on lossless input
```

Six ways of combining or re-encoding the same information, and the hindsight
ceiling on all of them is 50.4%. The constraint is not the combiner, the
representation, or the update schedule. It is that the constituent signals
carry ~0.4pp and break-even needs 4pp.

---

## 103.51  12:05 CT — selectivity tested at discretionary frequency, and it inverts

### The criticism that prompted it, which is correct

Every test in these notes samples **mechanically** — every third bar, every
turn, every zone touch — producing tens of thousands of entries. That is the
right way to test a *rule*, and the rules failed as rules. It is nothing like a
person taking four trades a day from a selected subset, and a mean over 29,000
mechanical entries cannot speak to whether a chosen 40 differ. §103.44 named
this as the one unfalsified possibility; the sampling design is why.

"This looks like prior patterns, let's try" is not a rule at all. It is
case-based reasoning, and it had never been tested.

### The test

40-bar close windows, z-normalised and unit-normed. For each query, the 50
nearest neighbours among windows that closed **at least 240 bars earlier** (no
overlap, no forward read), and what followed them. Trade only when the
neighbours are similar *and* agree. Then sweep both thresholds.

The question is not whether k-NN beats 50%. It is whether the hit rate **rises**
as selectivity tightens — a flat curve means no exploitable heterogeneity, a
rising one means there is.

```
17,524 resolved windows, base P(TP first) 0.4970
8,762 queries evaluated against >=500 purged earlier windows, 517 days

  similarity   agreement   n taken   per day    hit%
    top 100%        0.00     7,785     15.06   49.61
     top 50%        0.00     3,892      7.53   49.64
     top 19%        0.00     1,558      3.01   47.95
      top 9%        0.00       774      1.50   46.38
      top 5%        0.00       392      0.76   46.94
    top 100%        0.30       354      0.68   42.37
     top 50%        0.30       180      0.35   42.22
     top 19%        0.30        73      0.14   42.47
```

**The curve slopes down.** 49.6% taking everything, 46.4% taking the most
similar 9%. Requiring the neighbours to agree makes it worse again — 42%,
consistently, at every similarity level.

Note the frequency column: the tight end is 0.7 to 1.5 trades per day, which is
genuinely discretionary frequency rather than a mechanical firehose. The
hypothesis was testable at the right scale and it fails in the direction
opposite to the folklore: **resemblance to past patterns is mildly
anti-predictive, and consensus among resembling patterns more so.**

That has a plausible mechanism. A window that closely matches many historical
windows is, by construction, a *common* configuration — and common
configurations are the ones the market has had the most opportunity to price.
Distinctiveness, not familiarity, would be where any residual sat.

### What it does not settle

Similarity here is Euclidean distance on 40 bars of normalised close. A human's
"looks similar" is richer — session context, the news calendar, where price sits
against levels, higher-timeframe posture, how the tape felt getting there. This
refutes **one operationalisation** of similarity, not the concept. The general
version remains untestable from price data alone, which is exactly why
`qc_watch.py` logs the trader's own entries rather than arguing about them.

### On the incentive structure

The observation that a fake edge is cheap to manufacture and profitable to sell
is consistent with what the literature search found (§103.43): no study exists
testing the standard level stack on index futures, and the retail "base rate"
content that does exist uses 60-127 day samples with no significance testing, no
cost accounting, and no multiple-testing correction. The market for evidence is
thin because the market for **claims** is lucrative and the two are not
connected by any mechanism. A demo account, a screenshot, and a subscription
button require no measurement at all — whereas establishing a $1/trade effect
honestly needs ~1,605 round turns (§103.45).

That asymmetry is not a reason to disbelieve every practitioner. It is a reason
the evidence base looks the way it does, and a reason to prefer one's own logged
fills to anyone's published curve.

---

## 103.52  12:20 CT — the CNN as pattern matcher, built and null

### The clarified proposal

Not generative. A conv net trained to **match against the historical corpus** —
which is a different and better idea than next-bar prediction. §103.51 refuted
*Euclidean* similarity, but that is raw shape distance. A learned metric makes
"near" mean *similar outcome* rather than *similar picture*, and can find
structure raw distance cannot.

torch installed (2.14.0). Conv encoder (4 channels OHLC, 3 conv blocks, global
pool) -> 16-d L2-normalised embedding -> logit head. Temporal split: train on
the first 60%, retrieve neighbours from train only, evaluate on the last 40%.

### The diagnostic that settles it

```
epoch  5   val BCE 0.69343
epoch 10   val BCE 0.69337
epoch 25   val BCE 0.69332      best 0.69322
ln(2)                        =  0.693147
```

**The network converged to the base rate and never left it.** Best validation
loss sits 0.00007 above the entropy of a fair coin. This is not a retrieval
failure or a hyperparameter failure — gradient descent, given 10,514 labelled
windows and an architecture with the correct inductive bias for the task, found
no structure to descend into.

```
direct classifier on test:  AUC 0.5031   accuracy 49.00%

learned-metric k-NN selectivity sweep
  top 100%  agree 0.00   n 6,194   49.74%
  top  50%  agree 0.00   n 3,205   49.27%
  top  19%  agree 0.00   n 1,685   46.88%
  top   9%  agree 0.00   n 1,105   47.33%
  top   5%  agree 0.00   n   471   49.47%
  top 100%  agree 0.30   n   210   53.33%
```

The 53.33% cell is n=210, one of seven, and the adjacent cell (top 50% +
agreement) reads 45.36%. Given how many cells this project has watched die on
replication, it is noise and is recorded as such.

Learned similarity lands where Euclidean similarity landed. The selectivity
curve is flat-to-down in both metrics.

### Seven representations, one answer

```
hand-crafted features (33, GBM)          AUC 0.5165, net negative   §103.11
raw window, position-wise (300 feats)    50.76%                     §103.49
raw window, translation-invariant (SAX)  49.95%, below its control   §103.50
static ensemble of 18 indicators         50.19%                     §103.50
adaptive / Hedge reweighting             49.94% / 50.07%            §103.50
best single indicator in hindsight       50.40%                     §103.50
Euclidean k-NN, most selective           46.4%                      §103.51
learned-metric k-NN, most selective      47.3%                      §103.52
```

Eight ways of representing, combining, selecting or embedding the same
information. Every one lands between 46% and 51%. Break-even needs 54%.

The consistency is itself the finding: this is not eight failed attempts to find
an edge, it is eight independent estimates of the same quantity, and they agree.

---

## 103.53  12:30 CT — the cost lever quantified, and why the Combine forecloses it

### A correction first

My first pass applied MNQ's 34-tick volatility to every instrument. Wrong —
instruments move different amounts in their own ticks. Done in dollars, where
cost and movement scale together:

```
   hurdle = cost / (2 x typical 180s move in dollars)

instrument      cost $  180s move $    hurdle  need hit%  vs oracle
MNQ  micro        1.39        25.63     2.70pp     52.70%    -2.30pp
NQ   full         5.15       256.30     1.00pp     51.00%    -0.60pp
MES  micro        1.63        12.86     6.34pp     56.34%    -5.94pp
ES   full         5.15       128.60     2.00pp     52.00%    -1.60pp
```

**Fees are roughly flat per contract; tick value is not.** A full-size NQ moves
ten times the dollars of an MNQ on fees that are perhaps four times higher, so
the hurdle falls from 2.70pp to 1.00pp — and the gap to the measured oracle
(50.40%, §103.50) narrows from −2.30pp to −0.60pp.

This is the only lever in the whole project with a mechanism, a direction, and
a number attached. The full-size fee figures are **assumed** and would need
confirming from a real fill before anyone acted on them.

### And the account structure forecloses it

```
instrument       move $   typical moves of room in a $2,000 drawdown
MNQ  micro        25.63                                        78.0
MES  micro        12.86                                       155.5
ES   full        128.60                                        15.6
NQ   full        256.30                                         7.8
```

A trailing drawdown is fixed in **dollars**. Trading the instrument with the
best cost ratio cuts your room from 78 typical moves to 7.8. §103.26's geometry
is driven by room, and a tenfold cut in room is not bought back by a 2.7x lower
hurdle on a rule that remains negative.

**The Combine structurally selects for the worst version of the game.** It
forces micros, where fixed fees are largest relative to movement, and then caps
drawdown in dollars, so the instruments that fix the cost problem become
unplayable. Those two constraints are not independent — they compound.

That is the sharpest single statement this project has produced about why the
thing is hard, and it is not about the market at all.

### Where that leaves the future

```
1  THE MEASUREMENT      already running, zero marginal cost. qc_watch logs every
                        fill with conditions; ~1,605 round turns resolves
                        $1/trade. The only open question about THIS trader.
2  COST                 real, 2.7x available, and unavailable inside a Combine.
                        Requires own capital and a bigger contract. Changes the
                        game rather than the technique.
3  DIFFERENT DATA       L2 depth ladders, trade-direction tape, cross-asset
                        panels (§103.47). Untested, not disproven. The honest
                        version of "more parameters", and the only place a CNN
                        has a natural role (§103.52).
4  ACCEPT THE GEOMETRY  bold play, ~33% from a fresh $50k with zero skill.
                        Quantified, not a research question.
5  STOP                 the price-data question has converged: eight independent
                        estimates, 46-51%, against 54% needed.
```

Branch 1 costs nothing and is running. Branch 5 is already true for the
question the project was originally asked. Branches 2 and 3 are both real and
both require leaving the Combine — one for capital, one for data.

---

## 103.54  12:45 CT — self-audit: nine errors, and what they say about the capability question

The question is whether a frontier model can parse, pattern-match and trade with
consistency beyond a typical person. The best available evidence is this
session's own transcript, so here is the error record rather than a claim.

```
error                           class    caught by
5-day leg vs 1-day              config   THE USER
test suite collected 0 of 4     tooling  THE ADVISOR
OFI 43.93% "strongest signal"   stats    own cross-check (hit rate implied money
                                         the gross did not show)
window origin (mod)             config   landmark check vs the RTH volume spike
post-fix filter "m15"           config   span began before the code existed
swing pivot look-ahead          stats    result too extreme to be real
chop/trend t = +9.66            stats    causality audit
cost table by tick              arith    noticed while writing it up
pgrep false negative            tooling  ps cross-check

config 3 | stats 3 | tooling 2 | arith 1
caught by my own process: 7/9      caught externally: 2/9
would have produced a CONFIDENT WRONG CLAIM if unexamined: 6/9
```

**Nine material errors in one session.** Two of them ran live: the five-day leg
traded real money for hours on a rule whose economics had never been measured,
and four regression tests were reported as enforcement while collecting zero.

### What that implies, stated carefully

The errors were not caught by being clever. Every one was caught by a
**procedure**: run the null, replicate cross-instrument, audit what was knowable
at entry, check a landmark, reconcile to the cent, verify the span matches the
claim. The procedure is transferable and is not a property of the model.

What the model contributed was throughput and indifference. Eight
representations tested in an afternoon (§103.52), each with a control, and no
reluctance to retract §103.21 fifteen minutes after writing it — because there
was no money riding on it being true. Those are real advantages and they are
not about pattern recognition.

Against that: **6 of 9 errors would have produced a confident, articulate,
well-formatted wrong claim.** That is a worse failure mode than a person's
hesitant guess, because it is more persuasive. The t = +9.66 and the 19% inverse
edge both looked like the best findings of the day at the moment they appeared.

### The constraint that binds regardless of the learner

"Improvement and consistency" requires a feedback signal. §103.45 measured it:
sd/mean is roughly 36:1, so **~1,605 round turns to resolve a $1/trade effect**,
and ~5,000 at the armed window's volatility.

That number is a property of the market, not of the learner. A frontier model
and a typical person face the identical requirement. Any system that claims to
be improving faster than its feedback rate is fitting noise — and an LLM, given
a scoring function and iteration, will fit noise faster and more articulately
than a person will.

**Intelligence does not accelerate a measurement whose rate is set by variance.**
That is the ceiling on autonomous self-improvement here, and it is low.

### Where the advantage is actually located

Not in finding edges. Eight methods converged on 46-51% against 54% needed, and
a better analyst does not move a number that is a property of the fee schedule.

The advantage showed up in what did not happen: no naked positions, no stop
omitted, no size past the governor, 14 fills reconciled to the cent, the trade
cap refusing 14 live signals, the veto returning side=None at maximum conviction.
Account history records the alternative — a 25-lot hold that lost $980.50 in 147
seconds and came within $19.50 of a daily breach.

**The measurable contribution is in not-losing, not in winning.** That is
consistent with every number in these notes, and it is a smaller claim than the
question invites.

---

## §103.55 — Patience, and why I cannot measure it (2026-09-15, 22:5x CT)

The user pushed back on §103.54's all-negative sweep:

> "I feel the 'success' rate is being very pessimistic; I am holding long and
> letting stretch. We can only loose for so long, but remember, it swings."

They are right about the specific thing. §103.54 capped every trade at a fixed
window and scored anything still open as a miss. That is a test of a **time
cap on unconditional entry with a fixed TP**. Their method is conditional
entry + patience + discretionary exit. The sweep tested none of the three.

### What I tried, and how each one failed

Four attempts to measure "patience" without modelling the read. MNQ 1-minute,
2021–2025, 1,768,689 minutes, 7,698 sessions.

**1. Remove the cap.** Run to session end, DLL as the only stop.

    TP 40t: hit 78.4%   TP 80t: 60.1%   TP 120t: 46.1%

*Finding that survives:* the stop never binds. SL 800t / 2000t / 4000t
(25 / 10 / 5 lots against the 250K's $<REDACTED>) give hit rates identical to the
first decimal — 78.4 / 78.5 / 78.5. **The daily-loss floor is not what closes
these trades. The clock is.** Everything unresolved is a session-end mark,
not a stop-out. That is real, and it is in the user's favour.

**2. Condition on still being open at 30 / 60 min.** Hit rate falls 78.4% →
53.7% → 39.8%. *Rejected:* censored by the session clock. A trade open at
30 min has 30 fewer minutes of runway. Measures the clock, not the market.

**3. Same runway for both groups** (horizon 240m, wait 30m, R = 210m both).
Penalty survives at −17.7pp. *Suspected confound:* conditioning on "did not
travel T ticks in 30 min" selects quiet tape, and quiet tape stays quiet
(§103 Spearman ρ +0.653 early-vs-late range).

**4. Hold tape state fixed at the moment the clock starts.** The confound did
not explain it. Reweighting the patient group to the fresh tape mix left
−18.9pp at TP 40. Worse, the penalty is *largest* in live tape:

    tape      fresh   patient    delta
    dead      62.5%    58.1%    -4.4pp
    quiet     72.9%    58.4%   -14.6pp
    normal    80.3%    53.6%   -26.7pp
    live      86.6%    46.0%   -40.6pp

**5. In dollars, under the user's actual exit rule** (hold until green by G,
DLL the only stop, no fixed TP): waiting 30 min costs 34–61 ticks/lot.

### Why all five are wrong, and the user called it in advance

> "you'd be trying to capture my discernment and checks where they might not
> be visibly replicable"

The conditioning event leaks. **"Untouched for 30 minutes" is not a neutral
waiting state — it is evidence the position already went against you.** At
G = 4 ticks the patient group is 0.8% of entries: positions that failed to
show four ticks of green in thirty minutes on a market that travels ~30 ticks
per fifteen. That is not patience. That is a trade that has declared itself
wrong, and the −61t mean is the selection, not the holding.

Every unconditional proxy for "patience" degenerates into "hold a position
that has already declared itself wrong." That is not what the user does.
**This is a measurement failure, not a finding about their method.** Logged as
such. Do not cite §103.55 as evidence against holding.

Note this does NOT contradict the hold-until-green result (trades under 150t
of heat recover 92–99%, +$25/lot). That result conditions on *heat*, which is
a bounded, observable state. These condition on *time*, which is not.

### The measurable reformulation

Stop modelling the read. Price it. From the identity, at a cost of $1.22/lot:

    lots   DLL stop   target   p_geo    p_req    required lift
      25       800t      40t   95.24%   95.53%      +0.290pp
      15      1333t      40t   97.09%   97.27%      +0.178pp
      10      2000t      40t   98.04%   98.16%      +0.120pp
       5      4000t      40t   99.01%   99.07%      +0.060pp

The lift is nearly invariant to the target (0.290 → 0.244pp from 40t to 200t)
and scales inversely with size. **Smaller size against the same $<REDACTED> floor
is a lower hurdle**, the same conclusion as the bracket-width result.

And the asymmetry that matters:

    lift to establish at 95% confidence      n round turns
      0.3pp                                       20,276
      1.0pp                                        1,825
      3.0pp                                          203
     10.0pp                                           19

**The hurdle to be profitable is 0.29pp. The hurdle to prove you clear it is
20,276 round turns.** Those are different questions and only one of them has
to be answered to make money. The measurement will not resolve in this
lifetime; that is a fact about statistics, not about the user's edge.

### Live scorecard, 250K (ACCOUNT_B), n=4 — NOT ESTABLISHED

    09-15 18:28  x25  41.6m  +$700.00  +$28.00/lot   56t  WIN
    09-15 20:53  x25  13.3m  +$537.50  +$21.50/lot   43t  WIN
    09-15 22:15  x25  10.4m  +$900.00  +$36.00/lot   72t  WIN
    09-15 22:35  x5    5.4m  -$170.00  -$34.00/lot   68t  LOSS

    3W/1L   80 lots   gross +$1,967.50 (+$24.59/lot)   cost $97.60   net +$1,869.90

The cost column is the one term with an established sign and it is already in
their favour: 4 RTs / $97.60 on the 250K against 13 RTs / $463.60 on the 50K.
That is arithmetic, not discernment.

The single loss is the one they did *not* hold — 5.4 min against a 10–42 min
median on the three wins. Consistent with their thesis. n=1. Noted, not claimed.

---

## §103.56 — The +2SD VWAP reclaim, tested causally (2026-09-15, 23:2x CT)

The user supplied the chart behind the 23:05 trade and said the decision
"must account for something." It does — the entry was at a nameable level,
not a random price. So: name it, calibrate it, test it.

### Calibration first (this is the step that has burned me before)

Chart label reads `TSX VWAP ohlc4 session 1 2`, values 29,275.43 / 29,298.63 /
29,252.24 / 29,321.83 / 29,229.04 — VWAP ±1SD ±2SD, symmetric to the cent.
Grid-searched anchor × bar size × price source × SD type against those numbers:

    anchor   bars src    sd          VWAP      SD    dVWAP    dSD
    17:00CT  1h   ohlc4  vw     29,275.69   23.45    +0.26   +0.25   <- match
    18:00ET  1h   ohlc4  vw     29,275.70   23.45    +0.27   +0.25   (same anchor)
    08:30CT  1h   hlc3   simple 29,275.41   24.92    -0.02   +1.72
    18:00CT  1h   ohlc4  vw     29,275.83   24.57    +0.40   +1.37

**17:00 CT anchor, 1h bars, ohlc4, volume-weighted SD.** Residual 0.26 pts is
the open partial bar. My earlier freehand 1m-based reconstruction gave SD
27.91 against their 23.20 — a 13-point error at the 2SD band. Testing that
would have tested a different strategy. Calibrate before testing.

User's entry 29,328.00 sat +6.17 pts above the +2SD band. So the structure is:
**long the reclaim through the upper VWAP band.**

### The test

Bands from COMPLETED 1h bars only — the band in force during hour k+1 was
fixed at the close of hour k. Crossing evaluated on 1m closes. No look-ahead;
this is the property §103.55's patience tests lacked. Forward 60 min, truncated
at session end. MNQ/MES/MYM/M2K, 2021–2025.

    sym    n_sig    MFE    MAE      net  base net   lift  rot p50  pctile
    MNQ    9,710  68.3t  71.6t   -1.36t    +0.83t  -2.19t  +0.91t   19.0%
    MES   10,460  15.1t  16.4t   -0.77t    +0.09t  -0.86t  +0.02t    9.0%
    MYM    9,936  27.3t  29.9t   -2.05t    -0.40t  -1.65t  -0.29t    5.5%
    M2K    9,605  24.3t  25.3t   -0.66t    -0.06t  -0.60t  +0.05t   24.5%

Negative on 4/4, and in the LOW tail of its own 200-rotation null. The
rotation preserves signal density and clustering, so this is not an overlap
artifact.

**Does it predict magnitude?** No. Total excursion vs unconditional:

    MNQ 0.99x   MES 0.97x   MYM 1.01x   M2K 0.99x

Dead flat. It is not a volatility-expansion signal either.

**Does it predict direction?** Yes — mildly against.

    P(up) 60m   MNQ 49.0%  MES 47.5%  MYM 47.8%  M2K 48.2%
    baseline          51.6%       49.6%       50.4%       50.0%

2–2.6pp BELOW baseline on all four. Against a hurdle of +0.29pp.

### The user's own pre-specified refinement

They described the rule as "identify if there's a bounceback or a generalized
trend in the last 3." Classified each reclaim by the shape of the 3 completed
hourly bars before it. Lift vs each instrument's own baseline, in pp:

    shape       MNQ     MES     MYM     M2K    4/4?
    up3       -3.16   -3.30   -1.85   -1.44  all neg
    bounce    -1.37   -1.41   +0.64   -4.14  no
    down3     +0.59   -5.09   -9.20   +1.72  no
    other     -3.12   -1.69   -3.21   -1.58  all neg

Nothing survives. "bounce" is positive on MYM alone and −4.14pp on M2K.
"down3" swings +1.72 to −9.20. Signs flip, magnitudes swing — the standard
noise signature. The only 4/4 agreements are negative.

### What this rules out, and what it does not

RULED OUT: mechanically buying every +2SD reclaim. It is mildly negative,
consistently, and neither magnitude nor direction is informative in the
user's favour.

NOT RULED OUT: the user's selection. They take ~4 trades a day out of what
would be thousands of these crossings. The test says **the level contributes
nothing — so whatever edge exists is in the choosing, not the line.**

Their 23:05 winner is fully consistent with this. At P(up) ≈ 49%, one winner
is noise, and n=1 was never going to say otherwise.

Third named structure tested causally (after §103.25 entry and §103.55
patience), third empty result. The pattern across all three is the same and
it is worth stating plainly: **the observable levels do not carry the edge.
The selection does, and the selection is the part that is not observable.**

---

## §103.57 — The four regimes: hurdle vs edge (2026-09-15, 23:4x CT)

User asked what works in four scenarios: uptrend, downtrend, low vol, high
vol. Split into the half that is arithmetic and the half that is a test.

### Part 1 — the volatility axis is NOT a test. It is the identity.

Vol does not change the coin. It changes the bracket, and the hurdle is
cost/(TP+SL). MNQ, 2021–2025, bucketed on trailing 15-min range:

    tape       share  med 15m rng  bracket@1.0x  $risk/lot   hurdle    need
    DEAD      18.2%          29t           25t     $12.50   4.88pp   54.9%
    quiet     24.4%          53t           45t     $22.50   2.71pp   52.7%
    normal    24.5%          90t           76t     $38.00   1.61pp   51.6%
    live      26.8%         180t          153t     $76.50   0.80pp   50.8%

**A 6x swing in the hurdle, with no change in the odds.** This is certain and
needed no backtest. It is also the cleanest explanation of why the prior
account bled in DEAD tape: not worse reads, a 6x more expensive coin.

### Part 2 — ONE pre-registered hypothesis

Under hold-to-green, does FOLLOWING the 1h trend beat FADING it, by vol
bucket? Pre-registered bar, set before looking: >= 2 ticks in the same
direction in BOTH vol buckets, BOTH halves of the time split, rotation null
agreeing. Prior stated in advance: follow ~= fade, or follow slightly worse.

Causal: trend from 3 COMPLETED hourly bars; vol from the trailing 15 min at
entry; vol threshold FROZEN on 2021 and applied to 2022–2025; one entry per
hour so outcomes are not stacked inside a single move.

    sym  vol            n  share   EV fol   EV fad    diff     SE   22-23   24-25
    MNQ  low        2,208   50%   -2.76t   -3.05t  +0.29t  1.43t  -2.19t  +3.18t
    MNQ  high       2,243   50%   -1.61t   -3.08t  +1.47t  1.56t  +0.54t  +2.27t
    MES  low        2,136   50%   -0.62t   -0.84t  +0.22t  0.35t  +0.22t  +0.22t
    MES  high       2,135   50%   -0.72t   -0.57t  -0.15t  0.35t  -0.41t  +0.12t
    MYM  low        2,282   59%   -1.52t   -2.31t  +0.79t  0.50t  +0.94t  +0.65t
    MYM  high       1,594   41%   -2.98t   -1.59t  -1.39t  0.78t  -1.05t  -1.80t
    M2K  low        2,869   75%   -2.45t   -2.56t  +0.11t  0.50t  -0.53t  +0.73t
    M2K  high         944   25%   -3.55t   -1.38t  -2.17t  0.99t  -2.01t  -2.33t

    rotation null, MNQ high-vol: real +1.47t, null p50 +0.16t, sd 1.36t,
    percentile 87.5% -- not extreme.

**NULL.** Fails the bar on every clause. The high-vol bucket has the signs
disagreeing across instruments (+1.47 / −0.15 / −1.39 / −2.17) — the
falsifier fires. The low-vol bucket is 4/4 positive but the magnitudes are
+0.11 to +0.79 ticks, inside 1–2 SE, and MNQ flips −2.19 → +3.18 across the
time split at n > 2,000. That instability at that n is noise, not regime.

DESIGN BUG CAUGHT MID-RUN: the first pass used a fixed 70-tick vol threshold
calibrated to MNQ, which left MES/MYM/M2K with 106/348/235 entries in the
high-vol bucket. Those cells were meaningless. Re-bucketed on each
instrument's own 2021 median. Always check bucket SHARE across instruments
before reading a cross-instrument table.

### The synthesis, and it is the useful part

Back out the cost from EV follow to get gross:

    MNQ low -0.32t   MNQ high +0.83t   MES low +0.36t   MES high +0.26t
    MYM low +0.92t   MYM high -0.54t   M2K low -0.01t   M2K high -1.11t

**Gross expectancy is ~0 in every regime cell.** It does not become positive
in trends, or in high vol, or in low vol. What changes across regimes is the
HURDLE (Part 1, a 6x swing) — not the EDGE (Part 2, flat at zero).

    Regime tells you what you have to clear. It does not tell you whether
    you clear it.

POWER, stated before the result was read: cluster SEs are 0.35–1.56 ticks, so
the detectable difference is ~0.7–3 ticks. A null here means NOT DETECTED at
that resolution. It is not a verdict on the user's discretionary read, which
selects a few trades a day out of thousands of these hours.

Practical consequence, and it is actionable: the only lever that moved was
the bracket-to-cost ratio. That is the same conclusion as §103.55's required
lift table and the bracket-width result. **Trade where the hurdle is 0.80pp,
not where it is 4.88pp.** That is a statement about WHEN, and it is the one
thing in this whole file with an established sign.

---

## §103.58 — The bracket is a formality; the hand is the strategy (2026-09-16, 00:4x CT)

User: *"My tp isn't there to be filled. It's there because I can't exist
without it and a sl... check all my wins; they largely should be manually
closed."*

Checked against the order records, not memory. Exit order TYPE is decisive:
Market = closed by hand, Limit = target filled, Stop = stopped out.

    closed   sz    hold      net$   entry via   EXIT VIA
    18:28    25   41.6m   +669.50   Market      Market     <- hand
    20:53    25   13.3m   +507.00   Market      Market     <- hand
    22:15    25   10.4m   +869.50   Market      Market     <- hand
    22:35     5    5.4m   -176.10   Market      Stop
    23:05     5   14.7m    +91.40   Market      Market     <- hand
    00:28    40    4.3m   +331.20   Market      Market     <- hand

**5 of 5 wins closed by hand. The only loss is the only bracket fill.**
Zero limit targets have ever filled on this account.

CAUTION, stated first: that pattern is close to tautological. Take profit by
hand and let the stop handle losses and you get exactly this table whether or
not the reads are any good. It confirms the PROCESS description, not an edge.

### Were the targets even reachable?

    closed  entry       exit        TP set      reached?   you got
    18:28   29,280.25   29,266.25   29,256.75   no          +56t
    20:53   29,250.25   29,239.50   29,175.00   no          +43t
    22:15   29,300.50   29,318.50   29,326.75   YES         +72t  (TP worth +105t)
    22:35   29,322.75   29,305.75   29,409.00   no          -68t
    23:05   29,328.00   29,337.75   29,363.50   no          +39t
    00:28   29,315.50   29,310.75   29,303.25   no          +19t

Targets sit 49 to 345 ticks out. Five of six were never touched. The user's
description is literally accurate: the TP is a placeholder parked out of
reach to satisfy the platform, and the exit decision is entirely manual.

### The counterfactual -- leave the bracket alone

    closed   sz  YOU took    YOUR $   bracket resolves    BRACKET $      diff
    18:28    25     +56t      +700    TP @20:05             +1,175      -475
    20:53    25     +43t      +538    STOP @22:21           -4,375    +4,912
    22:15    25     +72t      +900    TP @22:16             +1,312      -412
    22:35     5     -68t      -170    STOP @22:35             -170        +0
    23:05     5     +39t       +98    STOP @23:32             -195      +292
    00:28    40     +19t      +380    still open (mark)       -640    +1,020
    TOTAL                    +2,445                        -2,892    +5,338

**Hand +$2,445 gross. Bracket -$2,892 gross. Difference +$5,338.**

### What this is and is not

NOT a clean edge measurement. Three reasons, all of which cut against it:
  1. n=6, and ONE trade (20:53) is 92% of the difference.
  2. The TP half of the comparison is rigged -- the user set unreachable
     targets by design, so beating them is trivial.
  3. The bracket being compared against was never a candidate strategy.

WHAT IS REAL: the STOP half is not rigged. The bracket would have stopped out
3 of 6 times, and the manual exit avoided all three. On 20:53 the user was
+43t, took it, and price then ran to the stop 88 minutes later for -$4,375.
That is a real avoided loss on a real order that was really resting there.

### Why this matters more than the entry work

§103.55/56/57 all failed to find anything in the ENTRY, and all failed the
same way: the edge lives in a selection I cannot observe. Exit quality is
different -- **capture is measurable from the fills themselves**, needs no
model of the read, and has no look-ahead. Measured so far:

    23:05   MFE 57t, took 39t   capture 68%
    00:28   MFE 26t, took 19t   capture 73%   (MAE 32t > MFE 26t)

The 00:28 trade is the cleanest case: MAE exceeded MFE, the target was never
reached, and price swept back up one minute after the exit. Holding to the
bracket meant -$640. The hand made it +$331.

**Reorient the measurement target.** 343 round turns to resolve a 0.29pp entry
edge is unreachable. Exit quality has a much larger effect size and is
scoreable per trade. Track capture and stop-avoidance from here.

---

## §103.59 — Swing stops: width is not the panic lever, size is (2026-09-16, 01:0x CT)

User's stated rule: *"I set sl at 5m or 15m recent opposites when more
volatile."* Stop beyond the recent swing extreme. This is a STOP PLACEMENT
rule, not an entry rule, so it escapes the selection problem that killed
§103.55/56/57. Causal, observable, testable. MNQ 1m, 2021-2025.

    tape    5m x3 stop  P(hit/60m)   15m x3 stop  P(hit/60m)   run PAST stop
    DEAD           14t      74.3%           26t      55.0%      27t vs  26t
    quiet          29t      68.4%           46t      51.0%      43t vs  41t
    normal         50t      64.6%           76t      48.4%      63t vs  60t
    live          104t      59.1%          149t      44.7%     113t vs 108t

The rule self-scales with the tape, 14t to 104t, automatically. Good.

**THE RESULT THAT MATTERS: widening the stop does not reduce the tail.**
Run-past is identical for the 5m and 15m stop at every tape state -- within
5 ticks at the median, and at p95 (495 vs 470) and p99 (852 vs 816) too.
Widening buys FEWER TOUCHES (74% -> 55%) and ZERO tail reduction.

How far price runs past your stop is a property of the tape, not of where you
put the stop. So the band width is not the panic lever. **Size is the only
lever on panic exposure.**

### Survival, live tape, room $<REDACTED>

    lots  $/tick   p50 loss   p95 loss   p99 loss   survives
      40   20.00      4,340     11,980     19,120       p95
      25   12.50      2,712      7,488     11,950       p99
      15    7.50      1,628      4,492      7,170       p99
      10    5.00      1,085      2,995      4,780       p99

**40 lots does not survive a p99 panic in live tape. 25 lots does, with $342
of margin.** The 00:28 trade was 40 lots. It worked; the sizing was still one
tail event from the account. Flag this, do not moralise about it.

### The user's own reduction, which is correct

> "Ultimately it becomes a game of 'will it go as low as I think it will'"

That is the right statement of the problem and it makes the skill question
concrete. The tape sets the BUDGET for how much "as low as I think" can
deliver:

    DEAD    median 15-min range   29t  =  $362 at 25 lots
    quiet                         53t  =  $662
    normal                        90t  =  $1,125
    live                         180t  =  $2,250

In DEAD tape there is nothing to be right ABOUT -- the budget is 29 ticks and
the round-turn cost is 2.44. The skill claim only has room to exist in normal
and live tape. This is the same "trade where the hurdle is 0.80pp not 4.88pp"
conclusion from §103.57, arrived at from the other direction.

And CAPTURE is the score for exactly that question, measurable per fill with
no model of the read: 68% (23:05), 73% (00:28). n=2.

---

## §103.60 — The first result that separates (2026-09-16, 01:0x CT)

User asked two things: where does "exit when it's genuinely up a relative
amount, not at the unseeable peak" place him, and is this just Asia-session
luck. Both are testable and neither needs a model of his read.

### Normalising his exits

Take and MFE expressed as multiples of the trailing 15-min range R at entry:

    closed  sz   R(15m)   took  took/R    MFE  MFE/R  capture
    18:28   25      60t   +56t    0.93   +61t   1.02     92%
    20:53   25     178t   +43t    0.24   +73t   0.41     59%
    22:15   25     162t   +72t    0.44  +117t   0.72     62%
    22:35    5     169t   -68t   -0.40    +6t   0.04   -1133%
    23:05    5     156t   +39t    0.25   +57t   0.37     68%
    00:28   40      84t   +19t    0.23   +26t   0.31     73%
    00:44   25      96t   +59t    0.61   +70t   0.73     84%

Median take on wins: **0.35 R**. Median capture: **71%**.

### The mechanical benchmark at the same aggressiveness

Random entry, his stop rule (15m swing extreme), 60m limit, Asia session:

    exit rule                capture   median take
    fixed target  k=0.35        37%         0.35R
    fixed target  k=0.50        44%         0.50R
    fixed target  k=0.75        52%         0.75R
    TRAILING stop 0.20R         14%         0.10R
    TRAILING stop 0.35R         19%         0.17R
    TRAILING stop 0.50R         26%         0.27R
    HIM                         71%         0.35R

FAIRNESS CHECK RAN AND WENT THE OTHER WAY. I expected the fixed target to be
handicapped -- it cannot ride, so capture is capped by construction -- and
built the trailing benchmark expecting it to close the gap. It did the
opposite: trailing stops capture 14-26%, far WORSE. The fixed target at 37%
was already the generous benchmark. At the same 0.35R take he gets 73%
against the best mechanical 37%.

    capture on wins  92, 59, 62, 68, 73, 84
    mean 73.0%  sd 12.8%  se 5.2%  95% CI [59.5%, 86.5%]
    vs 37%: t = 6.87, df 5, p = 0.0010, CI EXCLUDES the benchmark

**This is the first thing in this file that separates from its null at
conventional significance.** Everything before it was a null or a bug.

### What it is not

It is capture ON WINS. The one loss had MFE +6t and closed -68t; including it
drags full-sample capture to -99.3%. **High capture is not positive EV** --
you can capture 100% of a tiny MFE and still lose. What is established is
narrow and specific: WHEN A TRADE IS WORKING, THE EXIT EXTRACTS ABOUT TWICE
WHAT ANY MECHANICAL RULE WOULD. Nothing here says the entries are good, and
one exit like the 22:35 one erases several good ones.

### Asia is not special

    k       P(target)              capture
            Asia  Europe  RTH      Asia  Europe  RTH
    0.20   66.2%   66.1%  65.9%     27%    28%   28%
    0.35   54.4%   54.0%  54.2%     36%    37%   38%
    0.50   45.9%   45.4%  45.6%     44%    45%   46%
    1.00   27.7%   27.0%  26.4%     56%    58%   59%

Identical to within ~1pp at every k. The sessions differ only in SCALE: the
same k buys 22t in Asia and 49t in RTH, so the fixed cost is a larger
fraction of the move overnight. EV sits at ~-cost everywhere (-2.3t Asia,
-1.4 to -2.3t RTH). **Asia is not structurally favourable; it is structurally
identical but smaller, which makes it more expensive.** Third independent
route to the same conclusion as §103.57 and §103.59.

### The measurement target changes

    to establish a 0.29pp ENTRY edge        20,276 round turns
    to halve the CI on the CAPTURE gap          17 more round turns

Drop the 343 target. Track capture.

### On "almost a type of CV"

His described process -- 1h for direction, 15m for shape, 5/2m for entry,
stop at the recent 15m low, **wait until the shape reappears, then execute**
-- is literally template matching. That is what the CV/CNN proposal was
reaching for. It is the one architecture that matches the description. n=7 is
nowhere near a labelled shape library; note it, do not build it yet.

---

## §103.61 — The classifier was answering a different question (2026-09-16, 01:3x CT)

User, at 01:31: *"Does tape look normal? Looks dead to me on 5m."* He was
right and the tool was wrong.

    LAST 30 MIN
      envelope 175t   total path 508t   net displacement 1 TICK
      EFFICIENCY 0.2%  ->  1st percentile (historical median 7.7%)

    5m bar   range   body
    01:00     118t     3t
    01:10      69t    10t
    01:15      66t    14t
    01:25      77t    10t

Huge ranges, no bodies. `qc.py` read TAPE: normal, need 56.6%, because the
2-min range measures how far price TRAVELS. It says nothing about whether the
travel arrives. Both readings were correct; they answer different questions,
and only one of them was on screen.

I had dismissed the efficiency ratio earlier in this file as "tested,
orthogonal to stop-out rate." That was true and irrelevant. Stop-out rate is
not the question a discretionary trader is asking. "Is this going anywhere"
is, and efficiency is exactly that.

### Added

`data/efficiency_profile_MNQ.json` -- 153,844 windows, percentiles of 30-min
efficiency conditioned on tape state:

    tape         p1     p5    p25    p50    p75    p95
    DEAD       0.0%   0.7%   3.5%   7.3%  12.3%  20.5%
    quiet      0.2%   0.7%   3.8%   7.9%  13.2%  22.2%
    normal     0.1%   0.7%   3.8%   8.0%  13.7%  23.1%
    live       0.2%   0.8%   4.1%   8.7%  14.8%  25.2%

Nearly identical across states -- efficiency is close to INDEPENDENT of
volatility. That is why the range-based classifier could not see it: it is a
genuinely orthogonal axis, not a refinement of the same one.

`qc_daemon.py` now computes it over the last 30 completed minutes and
`qc.py` prints it as a second axis:

    TAPE  how much it moves   (2-min range)
    FLOW  whether it arrives  (30-min efficiency percentile)
          CHURN <10th, sloppy <35th, normal <70th, clean above

A CHURN read prints the caveat that a bracket still resolves in churn, just
not for a reason connected to a view.

**Lesson worth keeping: when the user contradicts an instrument, check the
instrument.** He was reading a chart; the tool was reading one scalar. The
scalar was accurate and the conclusion drawn from it was not.

---

## §103.62 — Session close, 2026-09-16 (250K, ACCOUNT_B)

    closed   sz    hold        net    $/lot    MFE    MAE   cap    exit
    18:28   25   2498s    +669.50   +28.00   +61t   -35t   92%  Market
    20:53   25    798s    +507.00   +21.50   +73t   -67t   59%  Market
    22:15   25    625s    +869.50   +36.00  +117t   -35t   62%  Market
    22:35    5    325s    -176.10   -34.00    +6t   -84t    0%    Stop
    23:05    5    885s     +91.40   +19.50   +57t   -17t   68%  Market
    00:28   40    259s    +331.20    +9.50   +26t   -33t   73%  Market
    00:44   25    477s    +707.00   +29.50   +70t   -27t   84%  Market
    02:15   40     60s    -728.80   -17.00   -15t   -66t    0%    Stop
    02:17   40     93s    +131.20    +4.50   +74t    -8t   12%  Market
    02:22   15    193s    +221.70   +16.00   +87t   -15t   37%  Market
    02:23   25     34s    +382.00   +16.50   +53t    +1t   62%  Market
    10:07   15    118s    +776.70   +53.00  +113t   -38t   94%   Limit

    12 RT  285 lots  10W/2L  gross +$4,130.00 (+$14.49/lot)  cost $347.70
    net +$3,782.30   balance $<REDACTED>   room $<REDACTED>

### Capture now n=10

    92, 59, 62, 68, 73, 84, 12, 37, 62, 94
    mean 64.3%   95% CI [46.4%, 82.2%]
    vs mechanical benchmark 37%:  t = 3.45, p = 0.00727

Down from 73% at n=6 -- the 02:1x fast cluster (12%, 37%) dragged it -- but it
still separates cleanly. This is the second independent confirmation of
§103.60 and it was collected live, not from history.

### Both losses were the only two bracket fills

    Market 9   Limit 1   Stop 2

Every loss is a stop. Every win is his hand, except one. The exception is the
new thing:

**10:07 is the first limit fill in the account's history.** Twelve trades,
eleven manual exits, one target reached. He placed it at the top of the purple
VWAP band -- my reconstruction puts +2SD at 29,550.98 and the fill at
29,527.75, so +1.70 SD, just inside. §103.56 found that BUYING the +2SD break
is mildly negative on all four instruments: the band is where moves stall.
That makes it a bad entry and a **good exit**, and he used it on the correct
side. First time a structure from that analysis has been usable for anything.

His own note on it: *"I would've closed manually when I saw it surge to 80
ticks, but it went faster than I could close."* The bracket beat his hand and
got 94% instead of ~71%. Worth tracking whether a band-placed target keeps
beating the manual exit -- that would be a second, separable skill from the
capture result, and it is the first evidence for it.

### MAE -38t on the winner

He flagged it himself: *"it easily could've gone the other way."* Correct --
he was 38 ticks underwater ($570 at 15 lots) in the first minute of a trade
that ended +106t. At 40 lots that heat is $1,520 and sitting through it is a
different decision. The 15-lot sizing is what made the hold cheap.

### He stopped here, and the arithmetic agrees

    day +$3,782.30   55% cap on a $<REDACTED> target = $5,500
    headroom $1,717.70

Two more trades like 10:07 and the target RESETS upward. Stopping at 69% of
the cap with the day green is the consistency rule played correctly, not
caution. Logged because the instinct was his, unprompted.

---

## §103.63 — Collation of all 25 round turns (2026-09-16, 10:3x CT)

Both accounts, every fill, tape state reconstructed at each entry from 1,741
minute bars.

    group                    n   lots med hold    $/lot        net capture
    ALL 25                  25    665      93s    +5.33     +2,731     35%
      wins                  16    400     156s   +15.57     +5,742     54%
      losses                 9    265      40s   -10.14     -3,011      0%

    50K (fast scalping)     13    380      40s    -1.55     -1,051     17%
    250K                    12    285     292s   +14.49     +3,782     54%

### What separates wins from losses

    median hold (s)       win  156      loss   40      p=0.044
    median MFE (t)        win   58      loss    6      p=0.000
    median MAE (t)        win   15      loss   26      p=0.149
    median size           win   25      loss   25      p=0.313
    median R at entry     win  112      loss  103      p=0.321
    median efficiency     win 11.4%     loss 6.8%      p=0.183

**Entry conditions do not separate.** Size, R, and efficiency at entry all
fail — consistent with eleven failed entry tests. Only two things separate,
and both are measured DURING the trade, not before it.

### The real finding, and it reframes the losses

**Every single loss had MFE <= 17 ticks.** Nine of them. Wins median 58t.
p = 0.000 on a Mann-Whitney.

The losses are not trades read backwards. They are trades where **the move
never came at all.** Only two of nine ever showed negative MFE (i.e. went
against him immediately); the rest simply sat in a few ticks of nothing until
the stop or his hand took them out.

That relocates the problem. It is not a direction problem. It is a
**when-to-enter problem** — and "when" in the sense of "is there a move
available", not "which way".

### The hold gradient is real AND endogenous — do not read it naively

    hold             n    W/L    $/lot  capture        net
    <60s            10    4/6    -3.74     17%     -1,439
    60-180s          6    4/2    +5.36     29%       +767
    3-10m            5    4/1   +12.73     48%     +1,266
    >10m             4    4/0   +27.94     70%     +2,137

Monotonic in all four columns at n=25, which is striking. But it is the same
leak as §103.55: **you hold longer when it is working.** A trade that never
moves gets cut or stopped fast, so short hold <-> no move <-> loss is partly
mechanical. The MFE result above is the proof — the short holds are the
no-move trades.

What is NOT explained by the leak: the capture column. Capture is normalised
by MFE, so it is not mechanically driven by whether the move came.
17% -> 29% -> 48% -> 70% is about extraction, not selection.

### Capture, all 16 wins

    mean 54.1%   95% CI [40.2%, 68.1%]   vs 37% benchmark: t=2.62, p=0.019
    250K wins 64.3% (n=10)      50K wins 37.2% (n=6)

**The 50K's capture is exactly at the mechanical benchmark.** Same trader,
same instrument, same week. The difference is pace: 40s median vs 292s. The
capture edge does not exist in the fast trades — it is not diluted there, it
is absent. This is the third confirmation of §103.60 and the cleanest, because
the control group is himself.

### Exit type

    Mkt    n=19  14W/5L   net +$3,034   capture 38%
    Limit  n=2    2W/0L   net +$1,188   capture 72%
    Stop   n=4    0W/4L   net -$1,491   capture  0%

Every stop is a loss; both limits are wins. Tautological in part (a stop only
fills when you are down), but the limit row is new: two fills, both wins, 72%
capture, and both placed at structure rather than parked out of reach.

### Cost

    50K  13 RT, 380 lots, $463.60
    250K 12 RT, 285 lots, $347.70

Nearly identical per lot. The 50K lost on 95 more lots of volume at a worse
per-lot, which is the cost x volume term doing exactly what it always does.

### NOT established

n=25, one trader, two days, one instrument. The hold gradient is confounded.
The MFE result is post-hoc by construction. Capture is the only claim with a
CI that excludes its null, and it is n=16.

---

## §103.64 — What the recordings actually show (2026-09-16, 12:4x CT)

~90 tape observations over 19 hours plus all 25 round turns. Four things that
are actionable rather than restatements.

### 1. THE GOOD QUADRANT IS A WINDOW, NOT A REGIME

    state                    share  median run    p75    p90
    live/normal + clean     18.7%          3m     7m    15m
    live/normal + sloppy    16.8%          3m     5m     9m
    DEAD                    20.2%          7m    17m    35m
    CHURN                   10.0%          1m     2m     3m

    P(still in the good quadrant | in it now)
      + 5m  59.2%
      +10m  43.0%
      +15m  33.1%
      +30m  23.7%

**Median run of the clean+live quadrant is THREE MINUTES.** By fifteen minutes
there is a 67% chance the conditions that justified the entry are gone.

His winning holds run 10-42 minutes. So either the entry state does not need
to persist (the move is already in motion when he takes it), or his long holds
are surviving state changes on something other than the state. Either way,
"wait for clean+live then hold through it" is not available -- the window
closes long before his hold does.

### 2. BAD TAPE IS STICKIER THAN GOOD TAPE, 2.3x

DEAD persists 7 minutes median and 35 at p90. Clean+live persists 3 and 15.
Waiting out a dead patch costs more than twice as long as the opportunity it
eventually produces. That asymmetry is why the cost of being early is real
even though the cost of being flat is zero.

### 3. HIS WORST BUCKET IS SLOPPY ENTRIES

    FLOW at entry    n  lots    W/L    $/lot       net   med MFE  capture
    CHURN <10        2    65    1/1    +3.96      +178      +37t     59%
    sloppy           3   105    1/2    -3.93      -541      +17t     73%
    normal          12   260    8/4    +9.11    +2,050      +28t     56%
    clean >70        8   235    6/2    +5.66    +1,043      +50t     47%

    losses median FLOW pct 45   wins 68   p=0.183

Sloppy is the only negative bucket. Median MFE there is 17t -- the same
threshold that separates all his losses (§103.63). Not significant at n=3,
but it is the one cell that agrees with the MFE finding.

### 4. THE NEW ONE: HE UNDER-HOLDS EXACTLY WHEN THE TAPE IS BEST

    clean >70   med MFE +50t   capture 47%
    normal      med MFE +28t   capture 56%

**In the cleanest tape he gets the biggest moves and extracts the smallest
fraction of them.** 50 ticks available, 47% taken. In merely normal tape,
28 available and 56% taken.

That is the opposite of what the capture result would predict and it is
specific enough to act on: when FLOW reads clean, his exit fires early. The
one counterexample is 10:07 -- clean tape, 94% capture, and the exit was a
LIMIT at structure rather than his hand. Two data points pointing the same
way: in fast clean tape the hand is worse than a placed order, and in slow
tape the hand is better.

n=8 and n=12. Not established. But it is the first behavioural asymmetry that
is conditional on an observable the tool already prints.
