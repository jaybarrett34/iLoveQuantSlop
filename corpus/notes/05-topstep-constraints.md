# 5. Topstep Constraint Model

All rules below verified against Topstep's own help centre / rules pages on
**2026-08-26**. Programme rules change — **re-verify before committing money or code.**
Where a figure came from a third-party blog rather than Topstep, it is marked
`[unverified]`.

## 5.1 Programme structure

`Trading Combine` → `Express Funded Account (XFA)` → `Live Funded Account (LFA)` → `Octagon`

The Combine and XFA are **simulated**. The XFA pays real payouts despite being SIM.
The LFA trades real firm capital.

## 5.2 Trading Combine parameters

| Account | Profit target | Max Loss Limit (trailing) | Max contracts | Max micros |
|---|---|---|---|---|
| $50K | $3,000 | $2,000 | 5 | 50 |
| $100K | $6,000 | $3,000 | 10 | 100 |
| $150K | $9,000 | $4,500 | 15 | 150 |

Micros and minis count at a **10:1 ratio**.

**Profit target VERIFIED 2026-09-09** (was `[unverified]`). It is not on the
parameters page or the MLL page — it is on the **Consistency Target** page,
help.topstep.com/en/articles/8284208, which states the $50K target as
**$3,000**, the best-day ceiling as **< $1,500**, and the penalty formula as
**Best Day / 0.50 = total profit needed** — exceeding it RAISES the target
rather than failing the account. Same page confirms MLL $2,000 / $3,000 /
$4,500 and that the MLL trails the end-of-day balance, is monitored intraday on
unrealised P&L, never moves down, and locks at the starting balance.

### The Maximum Loss Limit — mechanics that matter (verified, primary source)

This is the rule that decides everything:

- Starts at `start balance − MLL gap` ($<REDACTED> on a $50K account).
- **Trails the end-of-day balance**, never moves down.
- **Locks permanently** once it reaches the starting balance ($<REDACTED>).
- **Both realized AND unrealized P&L count toward it.** Topstep's wording:
  *"If your Net P&L hits the limit at any point during the day, your account is
  liquidated immediately."*

That third bullet is the one people miss. **An open losing position can liquidate
you before you close it.** Your bot's risk check must run on mark-to-market equity
continuously, not on realized P&L at trade close.

Worked example from Topstep's docs:
```
Start:  balance $<REDACTED>   MLL $<REDACTED>
Day 1:  +$500  -> balance $<REDACTED>   MLL trails to $<REDACTED>
Day 2:  -$500  -> balance $<REDACTED>   MLL STAYS at $<REDACTED>
```

**Structural consequence:** the danger zone is the *first $2,000 of profit*. Once
balance reaches $<REDACTED> the MLL locks at $<REDACTED> and never tightens again. Getting
from $0 to +$2,000 P&L is materially harder than getting from +$2,000 to +$3,000.
A bot should arguably size *smallest* at the start of a Combine and scale up after
the lock — the opposite of the intuitive "bank a cushion then swing" instinct.

### Session hours and the mandatory flat (verified)
- Topstep trading day: **17:00 CT → 15:10 CT** the next calendar day.
- **All positions must be flat by 15:10 CT.** Risk managers begin auto-flattening
  open positions and cancelling working orders at **15:08 CT**.
- *"Topstep does not permit holding positions from one session to the next."*

**Bot consequence:** the strategy must have a hard flatten scheduled before 15:08 CT
— do not rely on Topstep's auto-flatten as your exit, since you get whatever fill it
gets. Any strategy whose thesis spans the RTH close (notably the classic
close→open overnight anomaly) is structurally unavailable. Holding *within* one
trading day across the evening reopen is permitted, but exposes the MLL's unrealized
P&L check to thin overnight liquidity. See `07` §7.3.

### Daily Loss Limit
Optional in the Combine and XFA; **automatic in the LFA**. Triggering it is not a
violation — it is a forced stop for the session. Even where optional, **turn it on**:
it is a free hard backstop against a single catastrophic day.

### Consistency — 50% rule (Combine)
Best single day must be ≤ **50% of the profit target** ($1,500 on a $50K).
Breaching it does **not** fail you — it **raises your profit target** to
`best_day / 0.50`. Best days lock daily at 15:10 CT. Losing days do not reset it.
You cannot fix a violation by trading more the same day (that raises best day further).

**This forces a minimum of two profitable days** and caps per-day upside. For a bot
this is a hard constraint on the objective function: **maximise probability of a
modest, repeated daily gain — explicitly not expected value.**

## 5.3 Express Funded Account

- Starting balance **$0**; grows from profits. Up to 5 XFAs at once.
- MLL: $2,000 / $3,000 / $4,500 by tier. Breach closes the account.
- Two payout paths:
  - **Standard** — 5 winning days of $150+; max payout 50% of balance, cap $5,000.
  - **Consistency** — 3 days traded, 40% consistency target; cap $6,000.
- Consistency % = largest winning day ÷ total net profit, must be ≤ 40%.
- Profit split **90/10** in the trader's favour. Payouts final and non-refundable.
- Consistency resets to zero after a payout request.

## 5.4 Live Funded Account

- Sized by averaging eligible XFA tiers. **20% tradable immediately (min $10K),
  80% held in Reserve**, unlocked in 25% increments on profit milestones
  ($3K/$6K/$9K by tier), reviewed weekly.
- DLL automatic: $2,000 / $3,000 / $4,500.
- Account liquidated at end of day if balance drops below $1,000.
- Dynamic Live Risk Expansion adjusts position size with performance.

## 5.5 Automation rules — READ THIS BEFORE BUILDING (verified)

**Permitted:**
- Automated strategies in the **Trading Combine** and **Express Funded Account**.
- TopstepX API access via **ProjectX** — $29/month, ~$14.50 with the `topstep` code.
  REST at `api.topstepx.com`, SignalR/WebSocket at `rtc.topstepx.com`. JWT auth,
  24h tokens, API-key login recommended for bots. Rate-limited, HTTP 429 on excess.
- Building bots, custom risk rules, third-party tool connections, historical data
  pulls, backtesting and research on private servers, read-only dashboards.

**Prohibited — the ones that constrain the design:**
- 🚨 **"Automated trading via the ProjectX API is prohibited in the LFA."**
  Verbatim from Topstep's Live Funded Account Parameters page. **Note the precise
  scope: the prohibition names the ProjectX API specifically** — see §5.5a below,
  because that wording appears to leave a non-API automation path open.
- **No VPN.** Blanket and primary-sourced, from the Prohibited Conduct page:
  *"VPNs, proxy services, TOR, geo-location obfuscation, and other identity-masking
  services are not permitted at Topstep."*
- **API activity must originate from your personal device.** Verbatim from the
  TopstepX API Access page: *"All trading activity must originate from your personal
  device"*, and remote servers cannot place, modify or cancel orders.
  ⚠️ **Scope caveat:** this sentence appears on the *API access* page. A blanket
  "no VPS for any automation, ever" rule is asserted widely by third parties
  citing the Terms of Use, but I did **not** verify it in the ToU itself. The
  Prohibited Conduct page bans VPNs and does not mention VPS. Treat the
  personal-device requirement as **certain for API use** and **likely but
  unverified** as a general rule. `[partially unverified]`
- **No HFT.** No latency arbitrage.
- No exploiting SIM fills: no scalping algos relying on unrealistic fills, no
  hundreds of rapid orders for queue position, no exploiting gapped markets, no
  abusing tight brackets / auto-breakeven for favourable SIM execution.
- **"Unfair technology"** — *"using software, AI, ultra-high speed systems, or mass
  data entry to gain an unfair advantage"* (Prohibited Conduct). Deliberately broad;
  read it as a catch-all Topstep can invoke at discretion.
- **No coordinated trading** across accounts or with third parties to pool risk or
  hedge aggregate positions. Relevant if you ever consider running one bot across
  multiple XFAs — up to 5 are permitted, but running correlated strategies on them
  risks reading as coordinated trading. Clarify with support before doing it.
- No trading on behalf of others; no account stacking.
- No trading outside best bid/offer. No max position size into scheduled major news.
- No sharing API keys or committing them to public repos.
- Orders sent via API are **final** — no review, adjustment or reversal.
- No sandbox environment; test against Practice accounts.
- Topstep will not help set up or troubleshoot automation, and grants **no
  exceptions for errant trades or malfunctions.** A bug that blows the account is
  entirely your loss.

## 5.5a The Tradovate / TradersPost path — LIKELY CLOSED, see research/11-integration-indicators-and-api.md

⚠️ **Update 2026-08-27:** Topstep's own site now states *"TopstepX is the only
available trading platform for Topstep."* Third-party reporting says all
third-party platforms (NinjaTrader, Tradovate, TradingView, Quantower) were
removed in July 2025. **If accurate, the bridge described below no longer
exists**, and the only automation route is the ProjectX API — which is
explicitly prohibited in the LFA. See `11` §11.1. The section is kept for the
reasoning; treat its conclusion as probably obsolete.

### Original analysis (written before the platform-consolidation finding)

The LFA prohibition is scoped to *"automated trading via the ProjectX API."*
Topstep supports multiple execution platforms, **Tradovate** among them, and
third-party automation bridges (TradersPost, PickMyTrade) connect to Topstep
*through Tradovate credentials* rather than through the ProjectX API.

Vendor sources state that automation via Tradovate + TradersPost **is** permitted
in funded accounts, subject to the same conditions: runs from a personal device,
no VPS/VPN, no HFT, no SIM-fill exploitation, and daily risk ceilings respected.

**Confidence: [C], and unusually low.** The primary claim here comes from
TradersPost's own blog — a vendor with a direct commercial interest in the answer
being yes. I found **no primary Topstep statement** either permitting or
prohibiting non-ProjectX automation in the LFA.

**Action: this is the single highest-value question to put to Topstep support in
writing before building anything that assumes an automated LFA.** Get the answer
in email, not from a forum. The difference between "bot works through XFA payouts
only" and "bot works all the way through live funded capital" is the difference
between two quite different projects.

Note also that a bridge architecture (strategy → webhook → TradersPost → Tradovate)
introduces a third-party dependency in the execution path, adds latency, and means
your risk governor is no longer the last thing between your code and the market.
Even if permitted, that is a meaningful reliability cost given orders are final and
malfunctions are your loss.

## 5.6 Simulation: what the constraint actually costs you

`combine_sim.py` in the project root models the $50K Combine with the verified
rules above — EOD-trailing MLL that locks at start balance, intraday breach on
unrealized P&L, the 50% consistency rule raising the target, and per-round-turn costs.

Trader model: i.i.d. trades, $100 risk each, 6 trades/day, $4 round-turn cost,
reward:risk 1.5, 60-session horizon, 20,000 paths per row.

| Win rate | Edge/trade | Edge/day | **Pass** | MLL failure | Timeout |
|---|---|---|---|---|---|
| 30% | −$29.00 | −$174 | 0.0% | 100.0% | 0.0% |
| 35% | −$16.50 | −$99 | 0.1% | 99.5% | 0.4% |
| 38% | −$9.00 | −$54 | 1.4% | 93.5% | 5.1% |
| 40% | −$4.00 | −$24 | 6.5% | 79.5% | 14.0% |
| **41.6%** | **$0.00** | **$0** | **16.9%** | **61.3%** | **21.8%** |
| 42% | +$1.00 | +$6 | 20.7% | 55.9% | 23.5% |
| 44% | +$6.00 | +$36 | 45.3% | 31.4% | 23.3% |
| 46% | +$11.00 | +$66 | 72.1% | 13.5% | 14.4% |
| 48% | +$16.00 | +$96 | 90.0% | 5.0% | 5.0% |
| 50% | +$21.00 | +$126 | 97.2% | 1.6% | 1.2% |

Break-even win rate at R:R 1.5 including cost: **41.6%**.

### Three conclusions

1. **The model reproduces reality without assuming traders are bad.**
   At *exactly zero edge* the pass rate is **16.9%** and **61% of failures are MLL
   breaches**. Published industry figures: ~14% pass, ~7% ever paid, **~70% of
   failures from drawdown**. A fair coin plus a $2,000 trailing drawdown explains
   the observed outcomes. You do not need any further theory of trader psychology.

2. **The gradient is savagely steep.** 40% → 46% win rate (a 6-point move, worth
   $15/trade) takes pass probability from 6.5% to 72%. Small, real improvements in
   edge — *or equivalently, reductions in cost* — dominate everything else.

3. **Risk per trade is a first-class strategy parameter.** Holding edge fixed at
   R:R 1.5 / 55% win:

   | Risk/trade | Pass | MLL failure |
   |---|---|---|
   | $50 | 98.0% | 0.0% |
   | $100 | 99.9% | 0.1% |
   | $200 | 97.8% | 2.2% |
   | $300 | 92.5% | 7.4% |
   | $500 | 79.3% | 20.7% |

   **Identical edge, 20% failure rate purely from oversizing.** With a $2,000
   drawdown, $500/trade risk means four consecutive losses ends the account —
   an entirely ordinary occurrence at any win rate.

**Caveats, stated honestly.** The model assumes i.i.d. trades — real returns are
autocorrelated and volatility-clustered, so real losing streaks are *longer* than
modelled and these pass rates are, if anything, **optimistic**. A second optimism:
the sim charges only a *losing* trade's adverse excursion against the MLL, whereas
in reality a winning trade can trade deeply against you first — and since the MLL
counts unrealized P&L, that excursion can liquidate an account on a trade that
would have closed green. It also assumes a
stationary edge, no execution failures, and no behavioural deviation. Treat the
table as a comparative tool for reasoning about sizing and cost, not as a forecast.
