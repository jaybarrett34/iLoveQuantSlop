# 9. Next Steps — and what must be done before connecting anything to Topstep

## 9.0 First, a recommendation you did not ask for

**I should not be in the execution loop.** You asked what prework is needed before
attaching me physically to Topstep; the honest answer starts with "don't."

The reasons are not modesty, they're structural:

1. **Non-determinism cannot clear the gates.** Everything in `04` — walk-forward,
   DSR, PBO, permutation tests — requires a strategy that produces the same output
   given the same input. An LLM in the decision path cannot be backtested, so it
   cannot be validated, so by your own protocol it can never be approved to trade.
2. **Topstep's "unfair technology" clause names AI explicitly** (`05` §5.5). The
   wording is broad and discretionary. Being the test case is a bad use of a
   research budget.
3. **Orders are final and Topstep grants no exceptions for malfunctions.** A
   component that is occasionally unavailable, occasionally slow, and occasionally
   creative is the wrong thing to put between a strategy and an irreversible order.
4. **The architecture in `06` gives the risk governor veto authority.** That
   component must be deterministic, auditable and testable. It cannot be me.

**Where I am actually useful:** research (this file), writing and reviewing the
deterministic code, designing the backtest harness, auditing trade logs for *bugs*,
post-hoc analysis, and offline work like the nightly sentiment job (`08` §8.4) whose
output is a weak prior consumed by a deterministic sizer — never an order.

Build a deterministic system. Use me to build and audit it, not to run it.

---

## 9.1 The sequencing constraint nobody expects

**There is no free way to test against Topstep's infrastructure.**

The TopstepX Practice Account — free $150K sim, 15-lot max, unlimited resets — is a
perk that **requires an active Trading Combine subscription**. Cancel the Combine, or
hold only an Express account, and the Practice add-on stops working. There is also no
API sandbox (`05` §5.5).

**Consequence: the moment you start paying, you are paying while you debug.** So the
correct order is to push every piece of work that does *not* require Topstep as far
forward as possible, and subscribe only when the remaining unknowns genuinely require
their infrastructure.

Roughly: **90% of the prework needs no Topstep account at all.**

---

## 9.2 Phase 0 — Unblock (free)

- [ ] **Email Topstep support, question 0 (ask this FIRST):** does Tradovate —
      or any non-TopstepX platform — still connect to a Topstep account at all?
      If not, the bridge question below is moot and the LFA is unreachable by any
      bot. See `11` §11.1.
- [ ] **Email Topstep support, question 1:** does the LFA prohibition on "automated
      trading via the ProjectX API" also cover automation routed through Tradovate via
      a third-party bridge (TradersPost/PickMyTrade) executed from a personal device?
      (`05` §5.5a — decides whether the ceiling is XFA payouts or live capital.)
- [ ] **Email Topstep support, question 2:** the exact commission schedule per micro
      round turn, all-in. **This is the most sensitive input in every model here**
      and every number in `07` moves with it.
- [ ] Also ask: is a VPS prohibited for all automation, or only for ProjectX API
      activity? (`05` §5.5 — currently `[partially unverified]`.)
- [ ] Repo hygiene from day one: API keys in the macOS keychain or environment,
      never in the repo. Topstep bans committing keys to public repos, and orders are
      final if a leaked key trades.

## 9.3 Phase 1 — Data and backtester (the real work; no Topstep needed)

**Data acquisition.** Candidates, cheapest-first:
- **Databento** — offers **$125 in free credits**, CME MDP3 direct. Likely enough for
  a meaningful MNQ/MES historical pull at no cost. Best first stop.
- **FirstRate Data** — 7–15 years of MNQ/MES intraday (1/5/30/60-min + tick), flat fee.
- **PortaraCQG** — 1-minute default, other granularities available.

⚠️ **Contract roll is the trap.** Free or poorly-adjusted continuous series will
sabotage a backtest silently. Decide and document your roll convention (calendar vs
volume vs open-interest; ratio- vs difference-adjusted) before you write a strategy.

**Build, in order:**
- [ ] Data loader with explicit, documented roll handling.
- [ ] Purged + embargoed walk-forward harness (`04` §4.1–4.2).
- [ ] Cost model wired to the *verified* commission from Phase 0, not my $2.00 estimate.
- [ ] Config logger that records **every** parameter set ever tested — DSR needs the
      honest trial count, and the instinct is to forget the failures (`04` §4.3).

**🎯 The single best acceptance test for your harness:**

> **Reproduce the MNQ null result.** Take arXiv:2605.17724's setup — MNQ 5-minute
> bars, 2021–2025, predict whether the session close exceeds the 10:30 open by >10
> points, gradient boosting and LSTM, walk-forward across three OOS windows — and
> confirm your harness also finds **~50–51% accuracy and no significance.**
>
> If your backtester says that setup is profitable, **your backtester is broken** and
> you have found the bug before it cost you money. A known null result is the most
> valuable unit test available, and it is free.

I would not skip this. Most retail backtesters have look-ahead bugs, and this is the
cheapest possible way to find yours.

**Instrument choice — compute it, don't assume it.**
Naively MES looks cheaper (a $1.25 tick vs MNQ's $0.50 means commission is a smaller
fraction per tick). But the decision should be made on **cost drag per unit of
volatility**, not per tick: for a stop scaled to ATR, drag = `cost / (k × ATR × multiplier)`.
MNQ's larger ATR-in-dollars may well win. **This is a one-afternoon calculation once
you have data, and it sets the instrument for everything downstream.**

## 9.4 Phase 2 — Risk governor (standalone, before any strategy)

Build and unit-test this *before* you have anything to trade. It is the component with
the measurable edge (`06` §6.2).

- [ ] MLL proximity on **mark-to-market** equity, not realized P&L.
- [ ] Test cases that must pass: gap-through-stop; unrealized-P&L liquidation on a
      position that would have closed green; MLL trail-and-lock across the
      start-balance boundary; consistency cap halting the day.
- [ ] Hard flatten scheduled **before 15:08 CT** — do not let Topstep's auto-flatten
      be your exit, you get whatever fill it gets (`05`).
- [ ] Kill switch that works when the strategy is wedged.
- [ ] **macOS operational hazards** — the no-VPS rule means this runs on your Mac:
      - Sleep with an open position is a genuine hazard when unrealized P&L can
        liquidate you. Use `caffeinate` while flat-to-market is not guaranteed.
      - Network drop mid-position; Wi-Fi handoff.
      - Restart reconciliation: on boot, query broker state before assuming anything.
      - Idempotent order submission — never double-fire on a retry.
      - HTTP 429 backoff (ProjectX rate-limits).

## 9.5 Phase 3 — Hypothesis generation and killing

- [ ] **Pre-register each hypothesis in writing before testing it** (`04` §4.5 gate 1).
      A hypothesis discovered by sweeping is not a hypothesis.
- [ ] Candidates worth the effort, from this research:
      - Volatility-regime-conditional sizing (supported; `03` §3.2)
      - Time-of-day conditioning on the deseasonalised profile (supported; `02` §2.1)
      - Negative-news delayed reaction (`08` §8.4) — the one directional idea with
        a documented slow decay
      - Momentum as the only reflexive effect with a robust sign (`08` §8.2)
- [ ] Run each through all seven gates. **Expect nearly all of them to die.**

**This is the phase people skip, and it is the phase that determines the outcome.**
Killing hypotheses cheaply, in a harness you trust, is the entire game. A phase that
ends with "nothing survived" is a *successful* phase that saved you a Combine fee.

## 9.6 Phase 4 — Only now does money change hands

- [ ] Subscribe to a Combine → Practice Account unlocks → debug execution there.
- [ ] Forward-test in Practice for a meaningful sample (gate 7).
- [ ] Only then trade the Combine itself.

---

## 9.7 Kill criteria — decide these now, while it is cheap

Set these before you are emotionally invested. From `05` §5.6 and `08` §8.3:

1. **If nothing clears the seven gates, do not subscribe.** The gates exist to be
   failed. "Nothing worked" is a legitimate and common outcome of this research.
2. **If the harness cannot reproduce the MNQ null result, fix the harness before
   proceeding.** No exceptions — everything downstream is fiction until it does.
3. **Cap total spend in advance.** One Topstep provision was budgeted. Decide now
   how many Combine resets you are willing to fund, and stop there.
4. **Pre-commit to a re-validation schedule** (monthly walk-forward refit) rather
   than waiting for decay evidence that will not arrive in time (`08` §8.3).
5. **A drawdown breach is information, not bad luck.** If the governor let it happen,
   the governor has a bug — fix it before re-funding.

## 9.8 Honest expectation setting

Per `01` and `05` §5.6: at zero edge the Combine pass rate is ~17%, most participants
lose, and this research sweep did not hand over a positive-expectancy strategy. What it
did produce is (a) a cost structure you can genuinely control, (b) a sizing discipline
that measurably improves survival at fixed edge, and (c) a validation protocol that
will kill bad ideas before they cost money.

That is a good foundation for an experiment. It is not a foundation for an income
expectation. **Budget the Topstep provision as the cost of finding out.**
