# 48. The detection floor — "zero edge" was never the finding

2026-09-06. Prompted by the right objection: *"No way there's ZERO."*

Correct. Zero is not what 620 configurations measured, and saying so was
sloppy.

## 48.1 What we can actually see

Using a realistic rule's own variance (FVG, 8.9 trades/session, 1,017
sessions, per-session gross sd $506.54):

```
threshold                gross/session    per trade
t = 2.0  (weak)                $31.77        $3.56
t = 3.05 (our ceiling)         $48.45        $5.43
t = 4.05 (full ledger)         $64.33        $7.22
```

**DETECTION FLOOR: $5.43/trade.** Against a $3.22 round turn, we can only see
edges larger than **1.7x the cost**.

## 48.2 What that means

An edge of **$4.00/trade** — which at 8.9 trades a session is $36/session, or
roughly $9,000 a year on one contract — is **economically excellent and
statistically invisible to us**.

Sessions required to detect a given edge at t=3.05:

```
$ 1.00/trade  ->  30,040 sessions   119 years
$ 2.00/trade  ->   7,510 sessions    30 years
$ 3.22/trade  ->   2,897 sessions    11.5 years
$ 5.00/trade  ->   1,202 sessions     4.8 years
$10.00/trade  ->     300 sessions     1.2 years
```

We have **1,032 sessions**. Detecting a merely break-even edge would take
eleven and a half years of data.

## 48.3 The correct statement of the sweep result

Not: *"the retail canon has no edge."*

But: **"no edge larger than about 1.7x the transaction cost exists in the
retail canon on this instrument, at these timeframes, over four years."**

Everything smaller is unmeasurable here. That is a real and useful bound — it
rules out the large effects the marketing claims (70-75% win rates would be
enormous and trivially detectable) — but it says nothing about the small
ones.

## 48.4 The trap this creates

**Sweeping more configurations makes detection strictly worse.** Every added
trial raises the ceiling as sqrt(2 ln k): 620 trials gives 3.57, 2,000 gives
3.90. More searching does not find smaller edges; it hides them.

So the response to "keep looking" cannot be "test more variants of the same
thing." It has to be one of:

1. **Longer horizons** — but NOT for the reason I first wrote. See §48.6.
2. **Cross-section** — research/03-modeling-approaches.md §3.1's standing point: relative prediction
   across instruments is structurally easier than absolute prediction on one,
   and much of the common noise cancels. Every one of the 620 was
   single-instrument.
3. **Fewer, better-motivated hypotheses** — a pre-registered test of ONE idea
   faces a ceiling of ~1.96, not 3.57. Precision beats breadth.
4. **More data** — more instruments, more history, finer bars.

All three of the first are now under test (research/48-long-horizon.md-50). The fourth is a
standing constraint we cannot fix quickly.

## 48.5 What survives regardless

The magnitude model (research/44-volatility-microstructure.md) is not subject to this problem, because it is
not fighting a cost hurdle — it predicts move SIZE, validated
leave-one-year-out at OOS R2 = 0.120, positive in all four years, monotonic
across all ten deciles. Sizing does not pay a spread. That asymmetry is why
it is the only thing in this project that has survived.


---

## 48.6 ❌ CORRECTION — I conflated PROFITABLE with VISIBLE

§48.4 claimed longer horizons would make small edges *detectable* because the
cost hurdle shrinks. The long-horizon sweep tested that directly and it is
wrong in a way worth being precise about.

**What is true:** the cost-to-move ratio does collapse. $3.22 is 4.1% of one
sigma at a 15-minute hold, 1.1% at five hours, 0.2% at a month — a 20x
reduction in the hurdle.

**What is false, and was my error:**

1. *"Net improves with horizon even at zero edge."* No. Random signs on the
   same entries, 400 draws per hold, give net = **-$3.22 flat** across a 12x
   range of holds — as it must analytically. Cost amortisation contributes
   exactly nothing on its own. It does not manufacture edge; it only stops
   consuming one that already exists.

2. *"Longer horizons are easier to detect in."* **The detection floor RISES
   with horizon.** The dollar floor is ~3 sigma_h / sqrt(n_h); sigma grows
   like sqrt(h) while the number of independent observations falls like 1/h.
   Measured: **$1.44 at 15 minutes, $41.84 at one session, $792 at a month.**

So the correct statement is: **long horizons make a small edge PROFITABLE,
not VISIBLE.** Those are opposite properties and I ran them together. A tiny
edge held for a month clears its cost easily and is harder than ever to prove.

## 48.7 A confound in the hold ladder, worth remembering

Sweeping hold length naively is not a clean experiment. At hold 60 on a
78-bar session, only signal bars 0-16 leave room for the exit — so "longer
hold" silently becomes **"morning entry"**. Any ladder result must cap the
entry window at the same bar for every hold, or it is measuring time of day.

Also caught in the same sweep: a sign error in drift removal
(`side*(move - mu)`, not `side*move - mu`) that had produced 8 spurious
"significant after drift removal" cells.

## 48.8 And a control that proves nothing

The session-level rotation control built for that sweep has a null with
**sd = 1.00**. A permutation control whose null distribution is N(0,1) does
not add evidence — passing it merely restates the t-test. Its real value is
diagnostic: it confirms `stat_sessions()` is correctly calibrated and no
residual clustering remains. Worth knowing before treating any such control
as independent confirmation.
