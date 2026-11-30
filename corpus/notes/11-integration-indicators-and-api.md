# 11. Integration — Indicators and API

Researched 2026-08-27 against primary sources. Two tests are planned:
**(1) indicators**, **(2) AI awareness**. The first has a platform constraint
that changes how it must be run; the second is already built.

---

## 11.1 🚨 Platform consolidation — this invalidates an earlier finding

**TopstepX now appears to be the only platform Topstep supports.** Topstep's own
site states *"TopstepX is the only available trading platform for Topstep"* and
that it *"cannot connect to external platforms like TradingView."*

Third-party reporting (vendor blogs, `[C]`) says every third-party platform —
NinjaTrader, Tradovate, TradingView, Quantower — was removed in **July 2025**,
with new Combines TopstepX-only from 7 July and resets from 1 August. Same
sources say ProjectX became Topstep-exclusive and, from 28 February 2026, no
other firm offers it.

⚠️ **Conflicting evidence.** Topstep's help centre still carries a *"Quantower
Connection Instructions"* article, which contradicts "TopstepX only." That page
may simply be stale. I could not resolve this from primary sources.

### Why this matters more than it looks

**It probably closes the LFA automation loophole in `05` §5.5a.** That loophole
depended on routing automation through **Tradovate** via TradersPost — a path
that only exists if Tradovate still connects to Topstep. If TopstepX is genuinely
the only platform, then:

> The only automation route is the ProjectX API, and the ProjectX API is
> **explicitly prohibited in the Live Funded Account**. There is no bridge.

That would make the bot's ceiling the **Combine and Express Funded Account**,
full stop — exactly the conservative reading I started with, before the Tradovate
tip. **Fold this into the Phase 0 support email** (`09` §9.2): ask whether
Tradovate still connects at all, before asking whether a bridge would be legal.

---

## 11.2 Test 1 — Indicators

### The constraint (verified, primary source)

**TopstepX does not support custom indicators.** From Topstep's own help centre:
charts *"include all the standard indicators available in TradingView charts but
do not include the functionality for custom indicators, yet"*, and the limitation
is attributed to TradingView **commercial licensing** that is *"out of our
control."* The word "yet" is theirs; no roadmap or timeline is given.

What *is* built in: Topstep Daily Levels (ES/NQ/CL/GC), Sessions, Opening Range,
Initial Balance, Heikin-Ashi Trend, Trend Magic, SSL Hybrid, T3, VIDYA, Wave
Trend, TDI, Zero Lag MACD, Trend Cycle, Range Filter, Squeeze Momentum, VWMA
Bands, VWAP Bands, Fair Value Gap, Inverse FVG, Balanced Price Range, CVD, CVO.

### Why this does not block the test

**This is a charting limitation, not a computation one.** The distinction:

| | On the TopstepX chart | In your bot |
|---|---|---|
| Standard TradingView indicators | ✅ built in | ✅ trivially |
| **Custom indicators** | ❌ not supported | ✅ **already built** |

Your bot never needs their chart. It pulls bars from `/api/History/retrieveBars`,
computes whatever it likes locally, and submits orders through `/api/Order/place`.
`indicators/vol.py` already does exactly this — ATR, realized volatility,
**time-of-day volatility profile and deseasonalisation** (the research-backed one
their built-ins do *not* offer), percentile vol regimes, and a HAR forecaster.

So Test 1 is fully viable. It is just not *"custom indicator drawn on the
TopstepX chart."* It is **"indicator computed in your code, driving orders via
the API."**

### What you actually lose, and how to cover it

Visual verification. You cannot eyeball your indicator against price on their
chart, which is a real debugging loss. Mitigations:

1. **Log indicator state with every trade.** The schema in `10` §10.5 already
   carries `atr_at_entry`, `vol_regime`, `minute_of_day`. Plot locally from the
   log.
2. **Reconcile against a built-in.** Where one of their indicators overlaps
   yours (VWAP bands, opening range), compare your computed value against theirs
   on the same bars. Any divergence is a bug in your data pipeline — a free
   correctness check.
3. **Render your own charts offline** from the same bars the bot used.

### Test 1 design

- Compute indicators locally from API bars.
- Cross-validate at least one against a TopstepX built-in to prove the data
  pipeline agrees.
- Run the whole thing through the seven gates in `04` before it sizes anything.
- Log every indicator value at decision time so the analysis in `10` §10.4 is
  possible after the fact.

---

## 11.3 Test 2 — AI awareness

Already built and tested (`harness/llm_study.py`, `tests/test_llm_study.py`).
Nothing here is blocked by the platform findings, because none of it touches an
order.

Run order, per `10` §10.3:

1. **E1 — contamination.** Free, no trading, and it gates everything else. Size
   it first: `e1_power_required(0.05)` → **1,223 windows per group**. An
   underpowered null is not evidence of no contamination.
2. **E2 — self-consistency.** Establishes the noise floor.
3. **E3 — framing sensitivity.** No outcome data needed.
4. **E4 — calibration.** Useful even at zero edge, since a calibrated model is a
   valid *sizing* input.

Blinding (`10` §10.4) is not optional: score decisions with outcomes withheld,
then reveal and analyse residuals.

---

## 11.4 API facts (verified 2026-08-27)

**Endpoints**

| | |
|---|---|
| REST | `https://api.topstepx.com` |
| User hub | `https://rtc.topstepx.com/hubs/user` |
| Market hub | `https://rtc.topstepx.com/hubs/market` |
| Docs | `gateway.docs.projectx.com` |

Real-time is **SignalR over WebSocket**. User hub carries accounts, orders,
positions, balances; market hub carries trades, quotes, DOM.

**Rate limits — exact**

| Endpoint | Limit |
|---|---|
| `POST /api/History/retrieveBars` | **50 requests / 30 seconds** |
| Everything else | **200 requests / 60 seconds** |

Exceeding either returns **HTTP 429**.

`harness/broker.py` enforces both **client-side**, refusing a call *before* it
would breach rather than absorbing 429s and retrying. That choice is deliberate:
orders are final and there is no recourse for malfunctions, so a retry storm that
duplicates an order is far worse than waiting.

**Auth:** JWT via `/api/Auth/loginKey`, 24-hour validity, API-key login is the
recommended bot path. `/api/Auth/validate` refreshes.

**Cost:** $29/month, ~$14.50 with the `topstep` code, billed separately as
"Sim2Funded Solutions."

**History sizing.** 5-minute MNQ across the full session is ~276 bars/day; four
years ≈ 260,000 bars ≈ **261 requests ≈ 2.6 minutes** at the cap.
`fetch_history()` pages backwards, respects the limiter, de-duplicates page
boundaries, and does a **dry run by default** — it reports the plan and only
blocks if you explicitly pass `sleep`.

**One implementation note worth keeping.** Timestamps arrive in several shapes
(epoch ns, epoch s, ISO with `Z`, ISO with offset, bare dates). Comparing them as
*strings* silently truncates a paginated pull to a single page — I hit exactly
that. `_to_dt()` normalises everything to a datetime before any comparison.

---

## 11.5 Revised open questions for Topstep support

Ordered by how much they change the plan:

1. **Does Tradovate (or any non-TopstepX platform) still connect to a Topstep
   account?** If no, §11.1 stands and the LFA is unreachable by any bot.
2. If yes — is automation through it permitted in the **Live Funded Account**,
   given the ProjectX API prohibition names only that API?
3. **Exact all-in commission per micro round turn.** Still the most sensitive
   input in every model in this project.
4. Is a **VPS** prohibited for all automation, or only ProjectX API activity?
5. Any timeline for **custom indicator** support on TopstepX charts? (Nice to
   have; does not block the bot.)

---

## 11.6 Proceeding without a support email

Decision taken: no support email. Each open question resolved by research or by
adopting the conservative default. Where a question cannot be answered either
way, the default is chosen so that being wrong is *safe* rather than costly.

| Question | Resolution | Basis |
|---|---|---|
| Commission per micro round turn | **RESOLVED: $1.22** all-in | Primary source, verified `harness/costs.py` |
| Does Tradovate still connect? | **Assume no.** Bot targets Combine + XFA only; treat the LFA as manual-only | Topstep says TopstepX is the only platform. Being wrong costs an opportunity, not an account |
| VPS permitted for non-API automation? | **Assume no.** Run on your own machine | Compliance costs nothing; a violation can end the account |
| Custom indicators on their charts | **Confirmed unsupported** — compute locally instead | Primary source; does not block the bot |
| Real slippage | **Measure it** — `costs.calibrate_from_fills()` | No published figure exists; a few hundred fills settles it better than any table |

**The commission resolution is the significant one.** I had been flagging it as
the most sensitive unknown in the project since `03` §3.6. The verified figure is
**$1.22 round turn** for MNQ/MES/M2K — 19% cheaper than assumed. Effects:

- All-in MNQ cost with one tick of slippage: **$1.72**, not $2.00.
- European-wheel-equivalent stop: **~32 index points**, down from 37.
- American-wheel-equivalent stop: **~16 points**, down from 19.
- Every pass-rate table shifts slightly in your favour.

The qualitative conclusions are unchanged. `harness/costs.py` is now the single
source of truth — regenerate tables from it rather than hardcoding.

### Slippage is the remaining unknown, and it is measurable

Fees are published; slippage is not, because it depends on your sizes, your
times of day, and your order types. `calibrate_from_fills()` takes the fill
records the logger already produces and returns observed slippage per side,
p90, worst case, and an implied all-in round turn.

Verified against a paper session with 0.800 ticks/side injected: it recovered
0.800 exactly and reported the implied round turn rising from $1.72 to $2.02 —
which moves drag on an 80-tick stop from 4.30% to 5.05%.

**Run this after the first hundred live fills and regenerate every cost table
from the measured figure.** That closes the loop on the last assumption in the
model without asking anyone anything.

### Instrument choice, on verified numbers

| Symbol | Notional @ index | All-in RT | Cost / notional |
|---|---|---|---|
| MNQ | $<REDACTED> @ 20,000 | $1.72 | **0.00430%** |
| MES | $<REDACTED> @ 6,000 | $2.47 | 0.00823% |

Identical fees, but MES carries a $1.25 tick, so one tick of slippage costs 2.5×
more. Per dollar of exposure **MNQ is roughly half the cost of MES**. Confirm
against real ATRs once data lands — index levels above are approximate.
