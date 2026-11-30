# 18. Mass Hypothesis Search — Results

Six agents, six families, run 2026-08-27 on the explore tranche (2021–2024,
998 sessions). All used the shared `strategy_lab.evaluate()`; none wrote its own
backtest. Validate and vault were never touched.

## 18.1 Result: zero established candidates

| Family | Variants | Best t_beta | DSR | vs noise ceiling |
|---|---|---|---|---|
| Time structure | 91 | +2.70 | 0.67 | below |
| Volatility regimes | 89 | +2.48 | 0.47 | below |
| Volume / participation | 62 | +2.77 | 0.80 | below |
| Range / breakout | 44 | **+3.06** | **0.19** | above |
| Overnight / gap | 85 | +2.79 | 0.60 | below |
| Mean reversion | 110 | +0.46 | — | below |
| **Total** | **501** (incl. 20 prior) | | | **none established** |

**Noise ceiling at 501 trials on 998 days: t = 3.05.** That is the t-stat the
luckiest of 501 *random* strategies shows by chance.

The one result nominally above the ceiling — range/breakout at t_beta 3.06 —
has its own DSR at **0.19**, puts 69% of its profit in 5 trades, and collapses
to t = 1.64 when 10 trades are trimmed. It is the least robust of the set, not
the most promising.

## 18.2 🚨 A real flaw in my evaluator — all six agents found it independently

`evaluate()` computes the beta adjustment as a paired difference against
always-long **on traded days only**:

```
diff = net - beta = (sig - 1) · move
```

On a long day `sig = 1`, so **diff ≡ 0**. A long-only or long-heavy signal
therefore scores `t_beta_adj = 0.00` *by construction* and can never pass,
however good its day-selection is.

Six independent agents derived this and flagged it. The volume agent put it
best: testing "volume as a stand-aside filter on a long rule" is not weak under
this harness — it is **untestable**.

**Consequence: an entire class of hypotheses went unevaluated.** Real patterns
were found and correctly discarded as unpassable rather than as failures:

- `LONG after 2+ down days` — n=213, +26.2 pts, t=+2.19, positive all 4 years
- `LONG gap up + break prev high` — t=+1.97, 4/4 years

These are drift-harvesting, which is exactly what beta adjustment exists to
strip — but the harness cannot distinguish "harvests drift" from "selects good
days to harvest drift on," and those are different claims.

**Fix built in `aggregate_results.py`:** a matched-exposure random benchmark
(same trade count, randomly chosen days) that can see day-selection skill.
`strategy_lab.py` was deliberately not edited mid-flight.

Second flaw, same source: `deflate()` ran DSR on the **raw** net series, which
still contains index drift, making every reported DSR an upper bound. Also
fixed in `aggregate_results.py`.

## 18.3 The bound that explains all six results

Two agents derived it independently:

```
t_beta ≈ √k · (−mean move on short days) / sd(move)
sd(move) ≈ 156–157 points
```

So passing requires roughly **−31 pts/day over 100 shorts, or −20 pts/day over
250.** The 10:30→15:55 move distribution has mean +4.1 and sd 157.

**The real task is: find days that reliably fall 20–30 points, from pre-10:30
OHLCV alone.** 501 attempts did not. That bound is a property of the instrument
and horizon, not of any one family — it constrains every directional strategy on
this setup.

## 18.4 What converged

Independently, across six agents with no coordination:

1. **All non-beta content lives in short legs.** Not one long-side effect.
2. **Everything concentrates in 2022.** Volatility agent's per-trade net: 2021
   +4.04, **2022 +53.33**, 2023 +36.06, 2024 +23.79 — and with a one-day lag on
   the baseline, 2021 flips negative and 4/4 becomes 3/4.
3. **Volatility level carries no directional information.** 32 regime filters
   spanned t_beta −1.60 to +1.25, dead centred on noise, signs flipping
   arbitrarily between 60-day and 250-day baselines. Volatility only works as a
   *conditioner on someone else's direction* — exactly what `03` predicted.
4. **Every survivor is threshold-fragile.** Neighbouring grid cells sit at
   1.88–1.98 while the "winner" crosses 2.0 — a knife-edge in a swept grid.

## 18.5 A dataset limitation worth recording

The range/breakout agent declined to test **round-number proximity**, reasoning
that back-adjusted prices scramble real levels — 2021 bars read like
`15087.3447`, so genuine round numbers sit at an unknown roll offset.

Correct, and I had missed it. **Any level-based signal is untestable on
back-adjusted data.** Testing that family needs raw per-contract prices, which
is a different pipeline.

## 18.6 Verification quality

The overnight agent ran positive controls: a signal peeking at the 15:55 close
scores **t_beta +17.8**, and an off-by-one prior-day index scores **+17.6** —
against +2.79 for its best real variant. A leak in that family would have been
blatant. That is the standard the rest of this project should meet.

## 18.7 Standing conclusion

**No strategy has been found.** Six families, 501 honest trials, zero
established candidates. That is a legitimate and expected outcome, consistent
with two published MNQ studies and with `research/16-null-gate-results.md`.

**Do not carry any of these to validate.** Spending the validate tranche on a
DSR-0.67 lead would waste the one clean read available.

The open question worth pursuing is §18.2: the long-side hypotheses that were
structurally unevaluable. Re-running them under the matched-exposure benchmark
is the highest-value next search, because it is the one class of ideas this
sweep provably could not assess.
