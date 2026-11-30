# 12. Getting Started — concrete steps and real costs

Answers three questions: what Databento is for, what it costs, and the order to
do things in.

---

## 12.1 ⚠️ CORRECTION (2026-08-27, measured live)

**I was wrong below. Databento IS required.** The section that follows argued
ProjectX would probably suffice, reasoning from a documented 20,000-bar page
limit and the *absence* of a documented lookback limit. The lookback limit
exists — it is simply undocumented, and it is far tighter for intraday than
for daily bars.

Measured against the live API:

| Resolution | Earliest available | Span |
|---|---|---|
| Daily bars | 2025-08-27 | ~12 months (rolling) |
| **5-minute bars** | **2026-06-28** | **59 days ≈ 41 sessions** |

`search_contracts` returns only the **active** contract, though expired
contract IDs still serve bars if you construct them (`CON.F.US.MNQ.<M><Y>`).
That is not the constraint — every contract returns the same floor, so this is
a **hard rolling retention window**, not a per-contract lifetime.

**Consequence:** the MNQ null-reproduction gate needs 2021–2025 (≈944 sessions).
ProjectX supplies **41**. The gate, the anchor-paper replication, and the whole
exploration/validation/vault partition in `13` §13.4 all require an outside feed.

**Revised split of duties:**

| Source | Role |
|---|---|
| **ProjectX** | live quotes, order routing, recent ~41 sessions of 5-min bars |
| **Databento** | the 2021–2025 history everything in `13` is built on |

$125 in free credits still likely covers `ohlcv-1m` for MNQ over that range —
it is a compact schema. Check `metadata.get_cost` before pulling.

---

## 12.2 (superseded) Do you need Databento? Probably not.

I recommended it before checking what TopstepX's own API actually provides. It
provides more than I assumed.

**`POST /api/History/retrieveBars`:**
- **20,000 bars per request** — I had coded 1,000, a 20× error, now fixed.
- **No documented lookback limit.**
- Included with the TopstepX API subscription you'd be paying for anyway.

Re-sized with the correct figure, for 5-minute MNQ (~276 bars/session):

| Range | Bars | Requests | Time at the rate cap |
|---|---|---|---|
| 1 year | 69,552 | 4 | 2.4s |
| **4 years** | **260,544** | **14** | **8.4s** |
| 10 years | 695,520 | 35 | 21s |

Four years — the exact span the MNQ null-reproduction gate needs — is **14
requests, about eight seconds**, comfortably inside a single rate window.

**So: try ProjectX first.** Pull a year, check the data actually goes back that
far and passes `integrity_report()`, and only reach for a third-party feed if it
doesn't. `fetch_history()` is already wired for this.

**Two caveats.** `live=false` returns *sim* data and `live=true` returns live —
they can differ, so record which one a backtest used. And "no documented limit"
is not the same as "unlimited"; the only way to know the real depth is to ask for
a long range and see what comes back. That test is free.

## 12.3 What Databento would cost, if you end up needing it

- **$125 in free credits** on signup, expiring after 6 months.
- **Usage-based, $/GB** on uncompressed binary size. Encoding and compression
  don't change the price. No minimum.
- Batch downloads are billed **once**; re-download free for 30 days.

`ohlcv-1m` is a compact schema — nothing like full order book — so $125 goes a
long way for a couple of instruments. **Realistically your cost is $0**, and only
becomes non-zero if ProjectX history turns out to be shallow *and* you need many
years. Do not buy the $199/month CME subscription; that is for live feeds you
don't need.

## 12.4 Real cost to start

For the plan in `09` — bot targeting Combine + Express Funded:

| Item | Cost | Notes |
|---|---|---|
| Trading Combine | **~$85/month** | your figure; recurring per attempt |
| TopstepX API | **$29/month**, ~**$14.50** with code `topstep` | required for any automation |
| CME market data fees | **$0** | Topstep: *"This Data Fee Payment is for Live Funded Traders only"* — does not apply to Combine or XFA |
| Databento | **$0** | free credits; likely unnecessary |
| Everything built so far | **$0** | pure stdlib, no dependencies |
| **Total to begin** | **~$100/month** | |

### Worth considering: the Labs $25K Static Combine

From `11`: Topstep Labs offers a **$25K Static Trading Combine** — one-time fee,
**no subscription**, 90-day expiry, and an MLL that **never trails**. For a
research project that is arguably the better instrument:

- No recurring charge while you debug.
- The static drawdown removes the "first $2,000 is the dangerous stretch"
  problem entirely — room *grows* with the account (`05` §5.2).
- 90 days is a reasonable experiment window.
- `PaperBroker(static_mll=True)` already models it.

Smaller account and smaller targets, but if the goal is data rather than income
(`10` §10.6), the fixed cost and gentler risk geometry both favour it. Check
current availability — Labs drops are limited.

## 12.5 The order to do it in

**Step 1 — Local, free, today.** Nothing here needs an account.
```bash
python3 tests/test_harness.py     # prove the harness finds nothing in noise
python3 tests/test_broker.py      # prove the rule engine enforces the rules
python3 harness/costs.py          # verified fee model
python3 paper_run.py              # full stack, synthetic data
```

**Step 2 — Subscribe to TopstepX API** ($14.50 with the code). This is the
smallest useful spend and unlocks the data.

**Step 3 — Pull real MNQ history.**
```python
from harness.broker import ProjectXClient, fetch_history
c = ProjectXClient(transport=your_http, account_id=...)
c.login_key(username, api_key)
r = fetch_history(c, "CON.F.US.MNQ.Z26", "2022-01-01", "2026-08-01",
                  sleep=time.sleep)
```
Then `integrity_report()` and `roll_gap_report()` before trusting a single bar.

**Step 4 — 🎯 The MNQ null-reproduction gate.** Reproduce arXiv:2605.17724 on
your own harness and confirm you also get ~50–51% with no significance. **If your
backtester says that setup is profitable, it is broken** — and you have found the
bug for free. Do not proceed past this.

**Step 5 — E1 contamination test.** Free, no trading. Size it first:
`e1_power_required(0.05)` → 1,223 windows per group. Gates all other LLM work.

**Step 6 — Only now, a Combine.** Practice Account unlocks with it; debug
execution there before the real evaluation.

**Step 7 — After ~100 live fills**, run `costs.calibrate_from_fills()` and
regenerate every cost table from measured slippage rather than my 1-tick
assumption.

## 12.6 What would make me say stop

From `09` §9.7, restated because it matters most when you're invested:

- Nothing clears the seven gates → **don't subscribe to a Combine.**
- Harness can't reproduce the MNQ null → **fix the harness**, nothing else.
- E1 shows heavy contamination → LLM backtest results are void; that is a
  finding, not a failure.
- A drawdown breach the governor allowed → **the governor has a bug**; fix it
  before re-funding.

Steps 1, 4 and 5 are the ones that decide whether this is worth money. Two of
them are free and the third costs $14.50.
