# 6. Bot Architecture — linking the research to an implementation

Design derived from the constraints in `05` and the evidence in `01`–`04`,
not from a preferred tech stack.

## 6.1 Constraints that dictate the architecture

| Constraint | Source | Architectural consequence |
|---|---|---|
| No VPN (blanket); personal-device origination (API, at minimum) | Prohibited Conduct; TopstepX API doc | Runs on your personal machine. No cloud. Must survive sleep/reboot/network loss. |
| ProjectX API automation banned in LFA | LFA Parameters | Bot targets Combine + XFA by default. A Tradovate/TradersPost bridge *may* extend to the LFA — unverified, see `05` §5.5a. |
| No HFT | Prohibited Strategies | Bar-level (1–5 min) logic, not tick-scalping. Kills the LOB/DRL branch. |
| MLL counts unrealized P&L | Max Loss Limit doc | Continuous mark-to-market risk check, not per-close. |
| Consistency 50% (Combine) / 40% (XFA) | Consistency doc | Objective = repeated modest gains, not expected value. Daily profit cap needed. |
| Orders final, no recourse | API doc | Defensive coding, hard kill switch, no exceptions for bugs. |
| Rate limits, HTTP 429 | ProjectX docs | Backoff/retry; cache bars; never poll aggressively. |

## 6.2 Component design

```
┌────────────────────────────────────────────────────────────┐
│ RISK GOVERNOR         (highest authority — can veto all)   │
│  • MLL proximity check on MARK-TO-MARKET equity, always    │
│  • hard daily loss stop (use Topstep's DLL too)            │
│  • consistency guard: stop trading at daily profit cap     │
│  • max position, news-calendar flatten, kill switch        │
└────────────────────────────────────────────────────────────┘
            ▲ veto                    ▲ veto
┌───────────┴──────────┐   ┌──────────┴──────────────────────┐
│ SIZER                │   │ EXECUTION                       │
│  • vol-forecast (HAR)│   │  • bracket orders, always       │
│  • ATR/session-vol   │   │  • limit-preferred, slippage log│
│    scaled stops      │   │  • reconcile vs broker state    │
│  • uncertainty shrink│   │  • idempotent, restart-safe     │
└───────────┬──────────┘   └──────────┬──────────────────────┘
            │                          │
┌───────────┴──────────────────────────┴──────────────────────┐
│ SIGNAL  (deliberately the weakest, least-trusted component)  │
│  • time-of-day / session regime filter                       │
│  • volatility regime state                                   │
│  • OFI as a "don't trade into this" veto, not an entry       │
│  • simple, hypothesis-driven entry rules                     │
└──────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────────────────────────┐
│ DATA: ProjectX REST (history) + SignalR (quotes/user hub)     │
│ deseasonalised features; contract-roll aware; no look-ahead   │
└──────────────────────────────────────────────────────────────┘
```

**The inversion is the point.** In most retail bot designs the signal is the centre
of gravity and risk is bolted on. The literature says invert it: the signal is the
component with the least evidential support (§3.1), and the risk governor is where
the measurable edge actually lives (§5.6). **The risk governor holds veto power over
everything, and is the component most worth your engineering time.**

## 6.3 Build order

1. **Data + backtester first.** Purge/embargo-correct walk-forward harness
   (`04`), realistic cost model, contract-roll handling. Nothing else is
   trustworthy until this exists.
2. **Risk governor, standalone and unit-tested.** Simulate MLL breach scenarios
   including gap-through-stop and unrealized-P&L liquidation. Test the kill switch.
3. **Execution layer against a Practice account.** No sandbox exists, so use
   Practice. Verify reconnect, order reconciliation after restart, 429 backoff,
   duplicate-order prevention.
4. **Sizer** — HAR volatility forecast → stop distance → contracts, capped by the
   governor.
5. **Signal last, and keep it simple.** Anything you cannot justify as a
   pre-specified hypothesis is a parameter sweep waiting to overfit.
6. **Forward-test in SIM** for a meaningful sample before paying a Combine fee.

## 6.4 Objective function — get this right

Do **not** optimise expected P&L. The programme does not pay expected P&L; it pays
`P(reach target before breaching MLL, subject to consistency)`.

Concretely, from `05` §5.6 and the consistency rules:
- Cap daily profit at ~40–45% of the profit target and **stop trading for the day**.
  Exceeding 50% raises your target — pure downside.
- Size *smallest* during the pre-lock phase (balance below start + MLL gap), when
  the trailing drawdown is tightest; scale only after the MLL locks.
- Treat trades-per-day as a **risk parameter**. Every round turn is a certain −$2
  (§3.6) against an uncertain edge.
- Prefer many small winning days over few large ones — this is what both the
  consistency rule and the drawdown constraint reward.

## 6.5 Realistic expectations

Per `01` and `05`: at zero edge the Combine pass rate is ~17%, and a single Combine
fee is a small, bounded, entirely losable research expense. The bot does not create
edge — it can only (a) stop you destroying edge through oversizing and overtrading,
and (b) execute a pre-specified hypothesis without discretion.

Both are real and worth having. Neither is a money printer, and the evidence in
`01` is unambiguous that most participants lose. **Budget the Topstep provision as
the cost of an experiment, not as an investment.**

## 6.6 Open items to verify before building

- [ ] Exact TopstepX/Topstep **commission schedule** per micro round turn — I did
      not verify this and it is the most sensitive input to the whole model.
- [ ] Whether the Combine profit targets ($3K/$6K/$9K) are stated in a primary
      Topstep table — corroborated by third parties only.
- [ ] Current **ProjectX rate limits** (specific numbers) from `gateway.docs.projectx.com`.
- [ ] Whether "actively monitored" automation carries any *specific* documented
      requirement, or is only a general disclaimer.
- [ ] Practice-account availability and any differences in fill modelling vs XFA.
- [ ] 🔴 **Highest value:** written confirmation from Topstep support on whether
      automation via **Tradovate + TradersPost** (i.e. not the ProjectX API) is
      permitted in the **Live Funded Account**. Vendor sources say yes; no primary
      Topstep source found either way. This determines whether the bot's ceiling is
      XFA payouts or live funded capital.
- [ ] Whether the blanket VPS prohibition appears in the Terms of Use, or whether
      the personal-device rule is scoped to API use only.
- [ ] Whether running one strategy across multiple XFAs reads as prohibited
      "coordinated trading."

## 6.7 Two target architectures, pending that answer

**Path A — API-direct (confirmed permitted, Combine + XFA).**
Your code → ProjectX REST/SignalR → Topstep. Fewest moving parts, your risk
governor is the last thing before the market, and it is unambiguously allowed.
Ceiling: XFA payouts, capped $5–6K per payout at 90/10.

**Path B — bridge (unverified, potentially reaches LFA).**
Your code → webhook → TradersPost → Tradovate → Topstep. Adds a third-party
dependency in the execution path, adds latency, and displaces your risk governor
from the final position. Only worth building if support confirms it in writing.

**Recommendation: build Path A. Design the execution layer behind an interface so a
bridge adapter can be swapped in later if the answer comes back favourable.** Do not
architect around Path B on vendor-blog evidence.
