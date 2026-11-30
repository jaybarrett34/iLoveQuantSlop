# 8. Crowd Dynamics, Deliberate Variance, and Decay

This note takes the "middle ground" seriously: markets as reflexive systems where
patterns exist *because* participants believe them, appear and disappear, and where
a personal system needs heuristics plus explicit uncertainty rather than a single
optimised parameter set. Three things here are genuinely new results, not summaries.

---

## 8.1 The variance question — and why the answer flips on the sign of your edge

The proposal was to bake in explicit variance, like an LLM's temperature and top-k,
on the reasoning that a wider outcome distribution increases success.

**There is a classical result that settles this precisely.** Dubins & Savage,
*How to Gamble If You Must* (1965), on reaching a target before ruin:

> **Unfavourable game → BOLD play** (maximise variance) maximises P(reach goal).
> **Favourable game → TIMID play** (minimise variance) maximises P(reach goal).

A Topstep Combine is exactly a target-before-ruin problem. So the question
"does deliberate variance help?" has an answer, and it is **entirely conditional on
whether your edge is positive.** Tested in `bold_vs_timid.py` (20k paths/cell,
R:R 1.5, 6 trades/day, $4 cost):

| Edge regime | Win% | $25 | $50 | $100 | $200 | $400 | $800 |
|---|---|---|---|---|---|---|---|
| clearly negative | 38.0% | 0.0% | 0.0% | 1.4% | 10.0% | **13.6%** | 10.6% |
| slightly negative | 40.0% | 0.0% | 0.0% | 6.5% | 20.4% | **21.1%** | 15.5% |
| zero edge | 41.6% | 0.0% | 0.1% | 16.8% | **32.8%** | 28.4% | 20.3% |
| slightly positive | 44.0% | 0.0% | 1.9% | 45.3% | **53.3%** | 40.8% | 28.5% |
| clearly positive | 48.0% | 0.0% | 28.4% | **90.0%** | 81.0% | 61.2% | 43.2% |

**Read the $25 and $50 columns carefully:** those 0% figures at *positive* edge are
**timeouts, not ruin** — $25 per trade cannot reach a $3,000 target inside 60
sessions. Dubins–Savage assumes unlimited time; a Combine does not. So the clock is
a *second* constraint pushing back against timidity, and the real optimum at positive
edge is **"as timid as the horizon allows,"** not "as timid as possible." That is
itself a finding: two constraints squeeze from opposite sides, and the sweet spot
sits between them rather than at either extreme.

**The optimum migrates leftward — toward timid — as edge improves.** Exactly the
Dubins–Savage prediction, reproduced empirically. At a clearly negative edge,
going from $100 to $400 per trade takes pass probability from 1.4% to 13.6%: a
**tenfold improvement produced by variance alone, with no improvement in skill.**

So the intuition is not wrong. It is **conditionally right, in the regime you do not
want to be in.** If you have no edge, variance is the only thing that can save you.
If you have an edge, variance is the thing most likely to destroy you before it pays.

### 8.1a The consistency rule is an anti-bold-play device

This reframes Topstep's 50% consistency rule entirely. Re-running the clearly-negative
case with the rule enabled vs disabled:

| Risk/trade | Consistency ON | Consistency OFF | Delta |
|---|---|---|---|
| $100 | 1.4% | 1.4% | +0.0pp |
| $400 | 13.6% | 18.6% | **+5.0pp** |
| $800 | 10.6% | 26.1% | **+15.5pp** |

**The rule costs nothing at small size and is devastating at large size.** It does
not bind on a timid trader at all; it binds hardest on precisely the bold, negative-edge
trader Dubins–Savage says *should* be maximising variance. That is not an accident —
it's the rule doing exactly the job it exists to do. Any "just size up and get lucky"
plan is being specifically targeted by the rule set.

### 8.1b The right translation of top-k / temperature

The LLM analogy points somewhere valuable, but the mechanism is inverted:

- **Temperature on the decision** = randomising which trade you take. At positive
  edge this strictly hurts — you sometimes deliberately take the worse action. This
  is *variance injection in decision space* and there is no good case for it.
- **Top-k ensembling over parameters** = maintaining k plausible parameter sets
  instead of the single best backtested one, and averaging or allocating across them.
  This is *variance reduction in parameter space*, and it is the correct answer to
  "my backtest picked one config and I don't trust it."

The second is Bayesian model averaging wearing a different hat, and it directly
attacks the overfitting problem in `04`. **Ensemble the parameters; do not randomise
the trades.** If four plausible lookbacks all say go, that is information. If they
disagree, the honest response is a smaller position — not a coin flip.

That gives you the "explicit variance" you wanted, expressed as *position size
proportional to ensemble agreement*, which degrades gracefully instead of adding noise.

---

## 8.2 Reflexivity and crowd mathematics — what actually has support

| Effect | Support | Usable? |
|---|---|---|
| **Momentum is reflexive** | arXiv:2607.08907 — of momentum vs OFI at matched herd-signal amplitude, *only momentum* carries a robust self-reinforcing loop; OFI is comparator-dependent with **no robust sign** | Yes — and it says trend-following has a mechanism, while OFI does not |
| **Support/resistance self-fulfilment** | arXiv:2101.07410 — quantitative evidence of self-reinforcing beliefs at levels; arXiv:2103.02331 models it via optimal stopping | Weakly. Real but small, and every retail system watches the same levels |
| **Dealer gamma / 0DTE flows** | 0DTE ≈ 59% of SPX option volume (2025). Positive dealer gamma → mean-reverting, pinning into the close; negative gamma → trending, expansive | Mechanism is real; **sign is academically contested** — see below |
| **Alpha decay from crowding** | McLean & Pontiff (JF 2016): 97 predictors, **26% lower out-of-sample, 58% lower post-publication**, ~35% average decay | Yes — as a planning assumption, not a signal |

**On 0DTE, be careful — the literature genuinely conflicts.** One study finds 0DTE
*dampens* volatility via market-maker hedging (stronger order-flow reversals, muted
momentum, lower intraday vol). Another finds a 1-sd increase in 0DTE trading raises
volatility ~9.1%, driven by speculative retail. Both are serious work. The vendor
ecosystem (SpotGamma, MenthorQ, Quantower) presents this as settled; it is not.
Treat gamma positioning as a **regime descriptor** — "is today likely to pin or
trend?" — not as a directional signal, and rate it `[C]` until you read the primaries.

**The McLean–Pontiff number is the one to internalise.** Assume any edge you find
decays ~35% on publication and ~26% simply from being out-of-sample. Your personal
edge is not published, so the 58% figure doesn't apply — but the 26% out-of-sample
decay is pure overfitting and it applies to you in full. **Budget for your live
edge being roughly three-quarters of your backtest, before costs.**

---

## 8.3 The decay-detection problem — the hardest result in this file

You asked for a "relatively congruent rate": confirmation that live performance still
matches backtest. `indicators/health.py` implements a CUSUM sequential test for this.
It produced an uncomfortable answer.

**How many trades to detect a decay, at 80% power?**

| Edge lost | As sigmas | Trades to detect | Days @ 6/day |
|---|---|---|---|
| $6.00/trade (all of it) | 0.060 | **1,716** | 286 |
| $4.00/trade | 0.040 | 3,860 | 643 |
| $2.00/trade | 0.020 | 15,439 | 2,573 |

With a $6/trade edge against $100 per-trade noise, the signal-to-noise ratio is
**0.06 per trade.** Detecting that the edge vanished entirely takes ~1,700 trades —
nearly a year at six a day.

**Your $2,000 drawdown will resolve the question long before your statistics do.**

CUSUM calibration confirms there is no threshold that escapes this:

| h (sigmas) | Detected | Median lag | False alarm |
|---|---|---|---|
| 5 | 0.0% | — | 100.0% |
| 10 | 1.3% | 55 | 100.0% |
| 20 | 41.6% | 176 | 82.8% |
| **40** | **49.1%** | **336** | **17.3%** |
| 80 | 5.4% | 490 | 0.3% |

Best available trade-off is h ≈ 40σ: ~49% detection with a 17% false-alarm rate and
a **336-trade lag** (~56 days). That is the *good* option.

### What to do about it

This is a property of the noise, not of the estimator, so the answer is not a better
statistic. It is to **stop trying to detect decay from P&L**:

1. **Monitor the mechanism, not the money.** If your edge has a structural cause
   (a flow, a regime, a participant behaviour), monitor whether *the cause* is still
   present. A regime variable has a far better SNR than P&L does — you can measure
   "is dealer gamma positive today" with certainty, but you cannot measure "am I
   still profitable" for a year.
2. **Accept asymmetric error costs.** A false alarm costs a pause and a
   re-validation. A missed decay costs the account. Tune for over-sensitivity —
   the textbook 5σ threshold is badly wrong for this application.
3. **Use online change-point detection on inputs.** arXiv:2307.02375 applies Bayesian
   online change-point detection to aggregated order flow and beats ARMA(1,1)
   out-of-sample; arXiv:2407.16376 covers the time-varying-parameter case. Run these
   on your *features*, where the SNR is survivable.
4. **Re-validate on a calendar, not on a trigger.** Since you cannot detect decay
   reliably, schedule re-validation (monthly walk-forward refit) rather than waiting
   for evidence that will not arrive in time.

---

## 8.4 Close-of-session sentiment — a realistic assessment

The proposal: sentiment analysis at market close from news sources, on a cron, as a
weak directional prior — explicitly not something to lean on hard.

**The instinct to keep it weak is well-calibrated, and the literature is genuinely
mixed** — mixed in a way that partly cuts *against* this file's "volatility not
direction" thesis, so it's worth stating plainly:

- One study finds **headline** sentiment correlates significantly with market
  *returns*, but **not** volatility — while **Twitter** sentiment correlates with
  *volatility* but not returns. Source type matters more than technique.
- News **count** (volume, not sentiment) occurring overnight measurably improves
  next-period volatility forecasts (Bodilsen, *J. Applied Econometrics* 2025).
- The most interesting documented asymmetry: **positive news is priced quickly;
  negative news receives a long-delayed reaction.** A slow-decaying signal is exactly
  the kind retail latency can actually capture — unlike OFI, which dies in a second.

**But there is a hard structural problem with the close-of-session framing.**
The natural expression of sentiment measured at the close is the *overnight gap* —
and per `05`, Topstep forces flat by 15:10 CT and does not permit holding across
sessions. **The same rule that killed the overnight anomaly kills the obvious
sentiment trade.**

What survives:
- Use it as a **next-session conditioning variable**, not an overnight position:
  "yesterday's close sentiment was extreme → expect elevated open volatility →
  widen stops, reduce size, expect trend over chop." That feeds the sizer, which is
  the layer with actual evidential support.
- Use **news count** rather than sentiment polarity for the volatility input. It is
  the more robust of the two and needs no NLP judgement.
- Treat the negative-news delayed reaction as the one directional hypothesis worth
  testing — under all seven gates in `04`.

**Two cautions.** First, a nightly cron is where look-ahead bias enters most easily:
you must timestamp by *when the news was publicly available*, not when your scraper
saw it, or the backtest will be fiction. Second, an LLM scoring sentiment on
historical headlines has almost certainly *read those headlines in training* and
knows what happened next — see arXiv:2605.24564 on look-ahead bias in LLM
backtesting. Score with a small local model, or with a strict as-of prompt, and
validate on data past the model's cutoff.

---

## 8.5 The heuristics worth carrying

Consolidated, in rough order of confidence:

1. **Cost drag is your house edge and you set it with stop distance** (`07`). Highest
   confidence item in the entire file.
2. **Size against remaining drawdown room, not account balance** (`05`, `06`).
3. **Deseasonalise everything by time of day** before it reaches a model (`02`).
4. **Predict magnitude, act on direction only when forced** (`03`).
5. **Ensemble parameters; never randomise trades** (§8.1b).
6. **Assume your live edge is ~75% of backtest** before costs (§8.2).
7. **You will not detect decay in time — re-validate on a schedule** (§8.3).
8. **Stand aside is a position.** `size_position` returning zero in high vol is a
   feature (`07` §7.1).
9. **Variance helps only if you have no edge — which is a reason to fix the edge,
   not to add variance** (§8.1).
10. **Every rule in the programme is calibrated against a known failure mode.**
    The consistency rule targets bold play; the trailing drawdown targets
    martingaling; the flat-by-close targets gap risk. Reading the rules as a map of
    *how people actually blow up* is more useful than reading them as obstacles.
