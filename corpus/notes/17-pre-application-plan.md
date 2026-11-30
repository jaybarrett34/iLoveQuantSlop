# 17. Pre-Application Plan

Clock: purchased 2026-08-27, expires **2026-11-25**. ~63 trading sessions.
At $100/trade the sim needs ~63 sessions for a 66% pass shot at a 44% win rate.
**Slack is zero.**

## 17.1 The headline gap

Everything is built and validated **except the thing that matters**:

| Status | Item |
|---|---|
| ✅ | data pipeline, validation harness, null gate, cost model, sizing, PaperBroker, API auth |
| ❌ | **a validated strategy** |
| ❌ | order placement never exercised, even on Practice |
| ❌ | risk governor never run against live bars |
| ❌ | live slippage never measured |
| ❌ | restart / sleep / network-drop / kill-switch never tested |

The gate killed the only candidate. **We have a research instrument and nothing
to point it at.**

## 17.2 What delay costs

At a 44% win rate, $100/trade:

| Prep | Sessions left | Pass rate | Cost |
|---|---|---|---|
| 0 days | 63 | 66.8% | — |
| 7 days | 58 | 65.6% | −1.2pp |
| 14 days | 53 | 64.1% | −2.7pp |
| 21 days | 48 | 61.7% | −5.1pp |
| 45 days | 31 | 47.8% | **−19.0pp** |

**Roughly 1–2pp per week early, accelerating.** Two to three weeks of prep is
affordable. Six weeks is not.

**But the opposite error is worse.** Trading without a validated strategy turns
a 16.9%-at-zero-edge lottery into a *certainty* of learning nothing. Time spent
finding an edge is worth more than time spent trading without one.

## 17.3 Two tracks, run in parallel

### Track A — find a strategy (gates everything; do first)

Historical work, no clock dependency, but it blocks live trading.

- [ ] **Pre-register hypotheses in `hypotheses.md` BEFORE testing.** Each gets a
      written statement, a rationale, and a pass criterion. Anything discovered
      by sweeping is exploration, not a hypothesis (`13` §13.4).
- [ ] Partition: **2021–2024 explore freely · 2025 validate · vault untouched.**
      With five years of data the vault can be the last quarter of 2025.
- [ ] Test each through: purged walk-forward → year consistency → net of
      verified $1.72 friction → **beta adjustment** → DSR at honest trial count.
- [ ] **Log every configuration automatically.** `16` cost me ~20 trials in one
      afternoon; that already pushes DSR from 0.99 to 0.67.

Candidates, in order of prior support:
1. **Volatility-regime-conditional sizing** — supported (`03` §3.2); not a
   directional bet, so beta adjustment is less of a threat.
2. **Re-test arXiv:2605.04004's 14 signal families at verified costs** —
   trial count of one, since someone else pre-specified them (`13` §13.1).
3. **Time-of-day conditioning** on the deseasonalised profile — now measurable
   on real data, and the U/W shape is confirmed.
4. Negative-news delayed reaction (`08` §8.4) — needs a news feed; likely out
   of scope for this window.

**Expect nearly all to die.** That is the normal outcome and it is not failure.

### Track B — harden execution (uses the clock productively)

Can run alongside Track A. None of it needs a strategy.

- [ ] **Place a single order on the Practice account.** The execution path has
      never run. Orders are final and there is no recourse — the first one
      should be deliberate, tiny, and watched.
- [ ] Restart reconciliation: kill the process mid-position, restart, confirm it
      queries broker state rather than trusting a local cache.
- [ ] `caffeinate` wrapper so the Mac cannot sleep with a position open.
- [ ] Network-drop behaviour: pull the interface mid-position.
- [ ] Kill switch: prove it flattens when the strategy is wedged.
- [ ] Hard flatten fires **before 15:08 CT**.
- [ ] Run the risk governor against **live bars** in shadow mode (computing
      decisions, placing nothing) for a few sessions.
- [ ] After ~100 Practice fills: `costs.calibrate_from_fills()` → replace the
      1-tick slippage assumption with a measurement, regenerate cost tables.

## 17.4 Go / no-go

Do **not** place a live Combine order until all of:

1. A strategy has cleared all five checks in Track A, with an honest trial count.
2. The execution path has placed, modified and cancelled orders on Practice.
3. Restart reconciliation and the kill switch have been exercised.
4. Slippage has been measured, not assumed.
5. The governor has run a full session in shadow mode without intervention.

If Track A produces nothing by ~day 21, the honest move is **not** to trade
anyway. It is to accept that the $57 bought a validated research instrument, a
clean dataset and a real execution integration — and to keep the account for
Track B work. That outcome is explicitly allowed by the kill criteria in `09`
§9.7, and it is a far better result than forcing a trade to justify the fee.

## 17.5 What is genuinely ready

Worth stating, because the list above is all gaps: the infrastructure is in
better shape than most retail projects ever reach. Validated bidirectionally,
one real look-ahead bug already caught and fixed by its own acceptance test, a
verified cost model, a rule engine tested against all eight Topstep rules, and
five years of clean, roll-adjusted data. **The missing piece is the hard one,
and it was always going to be.**
