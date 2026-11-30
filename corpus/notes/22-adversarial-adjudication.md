# 22. Adversarial Adjudication — What Actually Survives

> # 🛑 CONTAMINATED — every number below spans explore + validate + vault.
> `short_horizon.bars()` had no tranche filter (`research/26-audit-critical.md` C1). §22.1's
> clock-artifact bug and fix are correct and stand. Everything downstream of it
> is re-derived in **`research/27-tranche-correction.md`**: §22.2's headline 1,729 / +4.78 / t 2.71
> becomes **1,387 / +4.31 / t 2.55** on explore; §22.3's characterization
> (50.1% / +64.3 / −56.1) turns out to be the **pre**-fix run and becomes
> **50.5% / +47.4 / −39.6, sd 63.0** (`27` §27.3); §22.2's deflation table
> charged 100 trials when the mechanical ledger now stands at **649**, where
> the ceiling is **3.13** and nothing clears. §22.6's "do not spend the validate
> tranche yet" was already moot — it had been spent.

An agent was tasked solely with **killing** the candidate. ~468 variants.
Verdict: **WEAKENED, not killed** — and it found a real bug in my evaluator.

## 22.1 🐛 The bug: a "volume filter" that was really a clock

`bars()` concatenates RTH-only sessions, so a naive 12-bar trailing window at
the open reaches back into the **previous day's 15:00–15:55 bars**. Late-session
volume is low; opening volume is enormous. Result:

| Slot | Time | Filter fire rate |
|---|---|---|
| 0 | 09:30 | **96.7%** |
| 1 | 09:35 | 93.4% |
| 4 | 09:50 | 38.9% |
| 12 | 10:30 | **1.2%** |

The "volume > 1.5× trailing" test fired on **97% of days at the open**. It was
detecting *the open*, not a volume burst.

**Proof it carried no signal there:**

| | n | net | t |
|---|---|---|---|
| slot 0, **with** volume filter | 1,245 | +3.980 | +1.36 |
| slot 0, **no filter at all** | 1,288 | +3.935 | +1.38 |

Identical. The filter added nothing. That clock component was **42% of trades
and 39% of P&L**, and is not significant on its own.

Fixed: `sh_lab.evaluate()` now requires the whole trailing window to be
same-session (`require_clean_hist=True`).

## 22.2 The honest numbers, post-fix

| Spec | n | net | t | Years+ |
|---|---|---|---|---|
| volume filter only, 1 tick | 1,729 | +4.78 | **+2.71** | 5/5 |
| volume filter only, 2 ticks | 1,729 | +4.28 | +2.42 | 5/5 |
| volume filter, **vol-scaled slip** | 1,729 | +4.29 | +2.43 | 5/5 |
| volume **AND** decisive body, 1 tick | 1,309 | +5.88 | **+2.71** | 5/5 |
| volume AND body, vol-scaled slip | 1,309 | +5.34 | +2.46 | 5/5 |

**The body filter's apparent improvement evaporated.** Its headline t=4.24 was
largely working *through* the clock component. Post-fix both specs give the same
t=2.71 — the body filter just trades less for the same result.

**One genuine gain:** vol-scaled slippage now barely hurts (2.71 → 2.43) where
before it was devastating (2.65 → 2.25, and dying by 3 ticks). Removing the
open-concentrated trades removed the trades most exposed to bad fills.

### Deflation

| Trials charged | Ceiling | DSR | Clears? |
|---|---|---|---|
| 100 (own search) | 2.53 | 0.576 | yes |
| 400 | 2.99 | 0.380 | **no** |
| 3,180 (project total) | 3.57 | 0.172 | **no** |

## 22.3 The characterization that narrows the claim most

**Win rate 50.1%. Sign-test z = +0.13. There is ZERO directional hit-rate edge.**

The entire mean comes from magnitude asymmetry: wins average **+64.3** pts,
losses **−56.1**. It survives winsorization, so it is not a tail artifact — it is
the normal signature of momentum with a fixed hold.

> The honest claim is **"continuation moves run ~15% larger than reversal moves
> after a volume burst,"** *not* "the volume burst predicts direction."

That is a much weaker and much more precise statement than anything said earlier
in this project.

## 22.4 Attacks that FAILED — what genuinely survives

| Attack | Result |
|---|---|
| **Tail artifact** | REFUTED. Two-sided trim 10/20/50/100 → t = 2.68/2.72/2.68/2.66; winsorise 1/2/5% → 2.78/2.79/2.83 |
| **Non-iid dependence** | REFUTED. Day-clustered +2.63, week +2.68, month +2.81. Block bootstrap P(mean≤0) = 0.004/0.002/0.001 |
| **Direction is spurious** | REFUTED. Always-long −0.92, always-short −1.30, random dir ≈ −costs, reversed **−6.47** |
| **Placebos** | Clean. Random unrelated bar: −2.72/−1.01/−2.77. No filter: +0.04 |
| **Hold=12 is a knife-edge** | REFUTED. Fine sweep 10–14 = 2.06/2.57/2.65/2.39/2.10 (smooth hump); walk-forward chose 12 independently in **all three** in-sample windows |
| **Threshold spike** | REFUTED. 1.1→3.0 all net-positive |
| **Walk-forward** | OOS positive **3/3** splits |
| **Data integrity** | Clean. 1,289 days, zero bad timestamps, top-50 trades on 50 distinct days |
| **Extreme episodes** | Survives. Excluding 2022 entirely *plus* SVB, the Aug-2024 unwind and the Apr-2025 tariff week: t=+1.86, 4/4 positive |

That is a genuinely severe battery and the effect came through it.

## 22.5 My own hypothesis was wrong, twice

I predicted the flat trailing baseline was detecting the intraday **U-shape**.
Two agents tested it directly and found the opposite: volume normalized against
the *same slot's* prior-20-day mean gives **t = +0.06 / −0.20 / −0.99**, and
adding a time-of-day gate *hurts* the signal.

What predicts is **local acceleration versus the last hour**, not
schedule-abnormal volume. The U-shape was not the confound — the *session
boundary* was, which is a different bug entirely and the one I actually shipped.

## 22.6 Standing state

**Not established.** A real but modest local volume-acceleration momentum effect,
outside the opening hour:

```
t ≈ 2.7 at 1 tick   ·   2.4 at 2 ticks   ·   ~1.0 at 3 ticks vol-scaled
n = 1,729   ·   5/5 years positive   ·   50.1% win rate
```

It clears its own search's ceiling and nothing wider. **The economics live or die
on whether a market order on a high-volume bar fills within 2 ticks** — which is
an execution question, not a research one, and is answerable only on the Practice
account.

**Do not spend the validate tranche yet.** The spec changed materially twice
today; pre-registering a moving target wastes the one clean read. Freeze it,
measure real fills first (`research/17-pre-application-plan.md` Track B), then decide.
