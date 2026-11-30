# 7. Indicators, and "is there an edge as good as black on roulette?"

## 7.1 Yes — indicators are the easy part

`indicators/vol.py` and `indicators/risk.py` are working, dependency-free
implementations of the research-supported side of this project. Everything in them
measures or forecasts **how much** the market moves, never **which way** — which is
the only side of the literature with replicated out-of-sample results (`02` §2.5).

| Function | What it does | Why it's here |
|---|---|---|
| `atr`, `realized_vol` | Wilder ATR, rolling realized vol | Baseline magnitude measures |
| `session_vol_profile` | Median abs return per time-of-day bucket | **The U/W shape.** Most-replicated intraday fact; most-ignored in retail code |
| `deseasonalize` | Divide returns by their time-of-day expectation | Makes one threshold work all session instead of firing constantly at the open |
| `vol_regime` | Percentile-rank vol vs its own history | Absolute thresholds break when the market changes character; ranks self-calibrate |
| `har_fit` / `har_predict` | HAR model, daily/weekly/monthly components | The workhorse of the vol-forecasting literature |
| `stop_ticks_from_vol` | ATR → stop distance in ticks | Fixed tick stops are a different bet at 08:35 vs 12:00 |
| `size_position` | Vol + drawdown room → contract count | The actual money component |
| `survives_streak` | Consecutive full stops until liquidation | Sanity check nobody runs and everybody should |

**A notable output:** at ATR ≈ 60 MNQ points, `size_position` returns **zero
contracts** on a $50K Combine — the stop the volatility demands cannot fit inside a
$2,000 drawdown. The indicator's most valuable signal is *stand aside*. This
contradicts the retail instinct that volatility means opportunity: on a tight
trailing drawdown, high volatility is mostly un-tradeable.

The `pre_lock_scale` parameter implements the `05` §5.2 finding — size smallest
while the MLL is still trailing, scale up only after it locks.

## 7.2 The roulette question, answered literally

`roulette_compare.py`. Three findings.

### A. Roulette-black odds, run through the Combine

$100 flat bets, 6/day, 1:1 payout, **no trading costs added**:

| Wheel | Win rate | Edge/bet | Combine pass | Ruin |
|---|---|---|---|---|
| European (single 0) | 48.65% | −2.70% | **4.1%** | 66.3% |
| American (double 0) | 47.37% | −5.26% | **1.4%** | 80.1% |
| Fair coin (no house) | 50.00% | 0.00% | **10.4%** | 48.9% |

**Reconciling this with `05` §5.6:** that table reports **16.9%** at zero edge,
this one **10.4%** for a fair coin. Both are right — they're different payoff
shapes. `05` uses R:R 1.5 at a 41.6% win rate (zero edge *after* cost); this uses
1:1 at 50% with no cost. That the two differ by 6.5 points at *identical expectancy*
is itself a finding: **under a trailing floor, the shape of the payoff changes
survival probability even when the expected value is the same.** Fewer, larger wins
clear a fixed target more reliably than many small ones.

**The premise needs correcting: betting black is a *losing* bet.** Matching it means
matching a −2.7% expectancy, which through a $2,000 trailing drawdown is a 4.1%
chance of passing. It is a benchmark to **beat**, not to aim at.

### B. Cost drag *is* your house edge — and it's a design parameter

> **UPDATED 2026-08-27 with verified fees.** Topstep's published micro
> equity-index round turn is **$1.22** (NFA $0.02 + exchange $0.70 + commission
> $0.50), not the $1.50 commission I had assumed — about **19% cheaper**. With
> one tick of MNQ slippage the all-in figure is **$1.72**, not $2.00. Table
> regenerated. See `harness/costs.py`, which is now the single source of truth.

For a stop of `S` ticks, cost drag as a fraction of the amount risked is

```
drag = cost_per_round_turn / (S × tick_value)
```

Contract count **cancels out** — drag depends only on stop distance. For MNQ at
$1.72 all-in per round turn:

| Stop (ticks) | Stop (MNQ pts) | $ risk/contract | Cost drag | vs. roulette |
|---|---|---|---|---|
| 10 | 2.50 | $5.00 | **34.40%** | far worse |
| 20 | 5.00 | $10.00 | 17.20% | far worse |
| 40 | 10.00 | $20.00 | 8.60% | worse than double-zero |
| **65** | **16.25** | **$32.50** | **5.26%** | **= American wheel** |
| 80 | 20.00 | $40.00 | 4.30% | between the wheels |
| **127** | **31.75** | **$63.50** | **2.70%** | **= European wheel** |
| 200 | 50.00 | $100.00 | 1.72% | better than any roulette |
| 400 | 100.00 | $200.00 | 0.86% | rounding error |

The cheaper fee moves the European-wheel threshold from a 37-point stop down to
**~32 points**, and the American-wheel threshold from 19 points to **~16**. The
qualitative conclusion is unchanged; the bar is slightly lower than I thought.

**This is the one genuinely good piece of news in the whole research file.**
Roulette's house edge is fixed by the wheel. Yours is set by your stop distance,
and you choose it. A ~37-point MNQ stop puts your drag at European-wheel level;
a 50-point stop beats every casino game on earth.

Caveat: this assumes slippage per contract stays constant with size. At micro
scale that's roughly true; it degrades as size grows.

### C. Comparable risk, two structures

| | Scalp: 20 contracts × 10-tick stop | Swing: 1 contract × 127-tick stop |
|---|---|---|
| Risk | $100.00 | $63.50 |
| Cost per round turn | **$34.40** | **$1.72** |
| Drag | 34.4% of risk | 2.7% of risk |
| Round turns to burn $2,000 in costs alone | **58** | **1,163** |
| At 6 trades/day | **10 trading days** | **194 trading days** |

Comparable risk ($100 vs $64), identical account. One structure destroys the account in
costs inside two weeks with no losing trades required; the other takes eight months.

**This inverts the usual retail intuition.** "Scalp small and often, keep stops
tight" is the single worst cost structure available. The drawdown constraint and
the cost structure point the same direction: **fewer trades, wider stops, smaller
size.**

## 7.3 So — is there a strategy I believe has a real edge?

**No, and I'm not going to invent one.** That's the honest answer, and `03` §3.1 is
why: the closest paper to this exact setup tested the obvious approaches on the
exact instrument and found nothing above a 51.8% base rate.

What I can defend:

1. **You can get your cost drag below any casino game.** Pure arithmetic, no
   prediction required. This is real and worth doing first.
2. **Drawdown-aware sizing raises pass probability at fixed signal quality.**
   From `05` §5.6: same edge, $100 vs $500 risk per trade moves failure-by-drawdown
   from 0.1% to 20.7%.
3. **Neither of those creates edge.** They stop you destroying it. A fair coin with
   zero costs still only passes the Combine 10.4% of the time (§7.2A). To get past
   that you need genuine positive expectancy, and nothing in this literature sweep
   hands you one.

### The one candidate worth investigating — now resolved, and mostly dead

I flagged the **overnight/intraday return decomposition** in equity indices as the
closest thing to a documented persistent anomaly in this asset class: historically,
index returns have accrued disproportionately in the overnight session. Its
feasibility turned entirely on Topstep's close-out rule, so I checked it.

**Verified (help.topstep.com, "When and What Products Can I Trade"):**
- All positions must be **flat by 3:10 PM CT**; risk managers begin auto-flattening
  open positions and cancelling working orders at **3:08 PM CT**.
- *"Topstep does not permit holding positions from one session to the next."*
- The Topstep trading day runs **5:00 PM CT → 3:10 PM CT** the next calendar day.

**Verdict — the classic formulation is dead.** The anomaly is measured close→open
(hold from the 15:00 CT RTH close to the 08:30 CT open). That spans the mandatory
flat at 3:10 PM CT, so it cannot be traded here. Full stop.

**A partial variant is structurally permitted.** Note the trading day *starts* at
17:00 CT, so holding from the evening reopen through to the next morning's RTH open
sits entirely **inside one** Topstep trading day and never crosses 3:10 PM CT. That
captures most, though not all, of the overnight window.

**Why I still would not build it:**
- The MLL counts **unrealized** P&L continuously (`05` §5.2). Holding through a
  full overnight session exposes a $2,000 buffer to thin-liquidity hours with no
  one at the keyboard — and Topstep grants no exceptions for malfunctions.
- Overnight gaps can jump straight through a stop. The drawdown floor does not care
  that your stop was well-placed.
- The effect is extremely well known, which is the standard profile of something
  already arbitraged.
- Automation would have to run unattended overnight on your personal machine, which
  sits awkwardly against the "actively monitored" framing of Topstep's automation
  policy (`05` §5.5).

So: a hypothesis that survives the rules on a technicality but fails on risk
structure. **I am not handing over an edge, because this sweep did not find one.**
The defensible position remains §7.3 items 1–3: drive cost drag below any casino
game, size against the drawdown rather than the account, and treat any directional
claim as guilty until it clears all seven gates in `04`.
