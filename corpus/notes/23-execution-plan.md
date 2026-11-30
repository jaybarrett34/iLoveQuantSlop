# 23. Execution Plan — measuring the last unknown

## 23.1 There is no Practice account

The API returns exactly one account:

```
id=90000001  25KTC-SKU-LAB-V2-DLL-669334-11677014
balance=$<REDACTED>  canTrade=True  simulated=True
```

Topstep's free 150K Practice Account requires an **active Trading Combine
subscription**. The Labs $25K Static is a **one-time fee**, not a subscription,
so it does not grant Practice access.

**There is no free sandbox.** Any fill measurement happens on the account you are
trying to pass. `research/17-pre-application-plan.md` Track B assumed otherwise and is wrong on that point.

## 23.2 Your whole operating domain is simulated

| Stage | Fills | Payouts |
|---|---|---|
| Trading Combine | **simulated** | — |
| Express Funded | **simulated** | **real**, 90/10, $4–6k cap |
| Live Funded | real | real — but **API automation prohibited** |

The bot never touches a real order book. So the slippage that governs your actual
payouts is **Topstep's sim slippage**, not the market's.

That is measurable — but it also means: **if the edge only exists because sim
fills are generous, it is both a rules violation (`05` §5.5 prohibits exploiting
unrealistic SIM fills) and something one config change deletes.**

## 23.3 The decision rule, fixed in advance

| Measured slippage | Verdict |
|---|---|
| ≤ 2 ticks | edge survives (t ≈ 2.4–2.7) — proceed |
| 3 ticks | marginal (t ≈ 2.1) — reduce size, keep measuring |
| **> 3 ticks** | **SIM ARTIFACT. Stop. Do not trade it.** |

## 23.4 The measurement *is* the first 60 trades

Do not run a separate slippage experiment that burns room for no P&L. Trade the
candidate at **1 contract** and log `price_intended` vs `price_filled` on every
fill. After ~60 trades you have the slippage number *and* 60 live trades.

**Why 60:** slippage is a mean of a low-variance quantity — ~60 fills gives
±0.25 ticks. Detecting the *edge* would need ~1,716 trades (`08` §8.3). Slippage
is **~30× cheaper to measure**, which is the entire argument for doing it first.

### Priced honestly

| Fills | Fees | If edge REAL | If edge ZERO | % of room |
|---|---|---|---|---|
| 30 | $37 | +$287 | −$67 | 6.7% |
| **60** | **$73** | **+$574** | **−$133** | **13.3%** |
| 100 | $122 | +$956 | −$222 | 22.2% |

If the edge is real you are up ~$570 while measuring. If it is fake you are down
~$133 — 13% of your $1,000 room — **and you have bought the answer.** That is
the cheapest available version of the only remaining question.

### Stopping rules — set now, before there is a P&L to rationalise

1. **Measured slippage > 3 ticks** → stop. Sim artifact.
2. **Room drops below $700** → stop. Preserve optionality.
3. **60 fills logged** → stop and re-evaluate regardless of P&L.
4. **Any governor breach the code allowed** → stop. The governor has a bug.

Rule 3 matters most. A run of good luck is exactly when you will want to skip
the evaluation.

## 23.5 Size discipline

**1 contract, always, during measurement.** On a $1,000 floor that means a
500-point adverse move kills the account, against a ~157-point daily sd — 
survivable. At 2 contracts it is 250 points, which is not.

Do not size up because early trades go well. The point of this phase is to buy
information cheaply, and size converts information-buying into gambling.

## 23.6 What must be built before the first order

Nothing about the strategy — all of that exists. What does not:

- [ ] **The bot has never placed a single order.** Not one, anywhere.
- [ ] Restart reconciliation — query broker state, never trust a local cache.
- [ ] Kill switch, exercised.
- [ ] Hard flatten before 15:08 CT.
- [ ] `caffeinate` so the Mac cannot sleep holding a position.
- [ ] Fill logger writing `price_intended` / `price_filled` per fill.

`measure_slippage.py` covers the logging and is dry-run by default. The rest is
`research/17-pre-application-plan.md` Track B, and it is now on the critical path rather than parallel to it —
because without a Practice account, the first order the code ever places is on
the live evaluation.

**That is the strongest argument in this file for building the safety rails
first.** There is no rehearsal available.
