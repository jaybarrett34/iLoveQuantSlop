# 14. $25K Static Combine — Recalibration

Purchased 2026-08-27. Every model in this project was built for the **$50K
trailing** account. This note recalibrates. Parameters verified against
help.topstep.com "Topstep Labs" the same day.

## 14.1 Parameters

| | $25K Static | $50K Standard |
|---|---|---|
| Balance | **$<REDACTED>** | $<REDACTED> |
| Profit target | **$2,000** | $3,000 |
| Max Loss Limit | **$1,000 STATIC** — floor fixed at $<REDACTED>, never moves | $2,000 trailing |
| Daily Loss Limit | **$500 MANDATORY** | optional |
| Consistency | 50% → best day ≤ $1,000 | 50% |
| Position limit | **2 minis / 20 micros** | 5 / 50 |
| Duration | **90 days, NO RESETS** | monthly rebill |
| Fee | one-time | recurring |
| On passing | XFA, $4,000 payout cap, free activation | XFA |

Three differences change the maths:

1. **The floor never moves.** Room starts at $1,000 and only grows. No lock
   event, and the limit never chases you upward.
2. **The $500 DLL is mandatory and is half your total room.** Two bad days ends
   it.
3. **90 days, one fee, no resets.** Timeout is now *terminal*, not a rebill.

## 14.2 🔄 The headline change: your binding constraint is the CLOCK, not the drawdown

On the $50K trailing account I concluded: size small, the drawdown is what kills
you. **That advice inverts here.** From `static_sim.py` (20k paths, R:R 1.5,
6 trades/day, verified $1.72 round turn), at a 44% win rate:

| Risk/trade | Pass | MLL failure | **Expired** |
|---|---|---|---|
| $25 | 0.4% | 3.8% | **95.8%** |
| $50 | 34.6% | 12.9% | 52.5% |
| **$100** | **66.4%** | 29.0% | 4.6% |
| $200 | 53.2% | 46.6% | 0.2% |
| $300 | 44.5% | 55.4% | 0.1% |

**At $25 per trade, 96% of paths simply run out of clock.** You never get near
the floor — you just fail to reach $2,000 in 63 sessions. At $300 the drawdown
takes you instead. The optimum sits where those two failure modes balance.

### Optimal risk per trade

| True win rate | Optimum | Pass rate there |
|---|---|---|
| 41.6% (zero edge) | $125 | 41.0% |
| 44.0% | $100 | 66.4% |
| 46.0% | $80 | 84.1% |
| 48.0% | $80 | 94.1% |

**Target ~$80–100 per trade.** Note it barely moves across edge levels — the
clock dominates, so you cannot size your way out of it by being careful.

⚠️ **This means raising `risk_frac`.** The default 0.05 against $1,000 of
starting room gives $40/trade, which the table says expires. Use **0.08–0.10**
early, dropping back toward 0.05 once room exceeds ~$2,000.

```python
from indicators.risk import static_25k, size_position
acct = static_25k(balance=25_000)
n, risk, why = size_position(acct, stop_ticks, risk_frac=0.08)
```

## 14.3 The mandatory DLL barely binds

| Win rate | Risk | DLL on | DLL off | Delta |
|---|---|---|---|---|
| 41.6% | $100 | 38.8% | 38.9% | −0.1pp |
| 44.0% | $100 | 66.1% | 66.2% | −0.2pp |
| 46.0% | $100 | 82.7% | 82.7% | +0.1pp |

At $80–100 per trade over 6 trades, you rarely reach −$500 in a session, so the
rule almost never fires. It becomes a real constraint only above ~$150/trade —
which is past the optimum anyway. **Don't design around it; do respect it.**

## 14.4 A bug this caught

`AccountState.locked` tested `mll >= start_balance`. For a static account that
is `24,000 >= 25,000` → **False**, so the sizer applied the pre-lock 50% size
reduction *permanently*. On a 90-day clock that is a reliable way to expire
without ever being at risk. Fixed with an explicit `static_mll` flag;
`static_25k()` sets it.

## 14.5 Contract limits are not binding

At ATR ≈ 13 points, a 1.5×ATR stop is ~20 points = **$40 per micro**. So
$80–100 of risk is **2–3 micros**, against a cap of 20. The limit never bites at
sensible sizing — if you find yourself near 20 micros, the stop is far too tight
(see the cost-drag table in `07`).

## 14.6 What carries over unchanged

- Cost model (`harness/costs.py`) — fees are per contract, not per account.
- Cost drag arithmetic and the ~32-point European-wheel stop (`07`, `13`).
- Every validation gate (`04`) and the exploration discipline (`13`).
- The whole LLM study (`10`) — it touches no orders.
- All indicators.

## 14.7 What changed in code

- `harness/broker.py` — `labs_25k_static()` preset.
- `indicators/risk.py` — `static_25k()` helper; `static_mll` and
  `sessions_left` on `AccountState`; the `locked` fix.
- `static_sim.py` — new; Monte Carlo for this account.
- `combine_sim.py` unchanged — still models the $50K trailing account for
  comparison.

## 14.8 Revised plan

The 90-day clock makes sequencing urgent in a way the monthly rebill did not.
**The clock starts at purchase, not at first trade.**

1. **TopstepX API subscription** — $14.50 with code `topstep`. The only purchase
   left, and it gates everything.
2. **Pull MNQ history**, run `integrity_report()`.
3. **MNQ null-reproduction gate** (`13` §13.1). Do not skip under time pressure.
4. **Practice account** — debug execution while the clock runs on an account you
   are not yet trading.
5. **Re-test arXiv:2605.04004's signal families at verified costs** — the
   cleanest pre-specified hypothesis available, trial count of one.
6. Trade only what clears the gates.

Budget the days. Losing two weeks to a data bug costs 22% of the window.
