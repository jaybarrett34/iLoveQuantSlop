# 98. Dissecting "Catching the Rug" before building anything on it

2026-09-09. arXiv:2608.20271 is the strongest evidence found for the memecoin
idea (research/97-memecoin-scoping.md). Applying this project's own standards to it *before* a
clean-room implementation. This is a critique of a preprint, not a dismissal —
its methodology is better than most of what is in this space.

**Confidence [B]**: arXiv preprint, ~3 weeks old, not peer reviewed.

## 98.1 What it gets right, stated first

- **Rolling time-series CV, historical-train / future-test, one-shot final
  window.** This is the design research/27-tranche-correction.md had to retrofit into this project after
  getting it wrong. They did it from the start.
- **They report the failure.** Cross-platform MCC collapsing to ~0/negative is
  disclosed, not buried. That is rarer than it should be.
- **Scale.** 6.4M tokens, 7 months.
- **No code-level features**, which means the method is portable to chains
  where contracts are not the attack surface.

## 98.2 W1 — the headline metric is the flattering one

They lead with **F1 0.7885**. With a base rate of **81.9% rugs**, F1 on the
majority class is near-meaningless: always-predict-rug scores F1 ~0.90. The
honest number is the one they also report, **MCC 0.3947**, which is a
correlation-like measure where 0 is chance. **0.39 is real but modest** — it is
not a separating classifier, it is a tilt.

Anyone reading the abstract and seeing "0.79" will over-estimate this by a lot.

## 98.3 W2 — the `Idle` label plausibly leaks the future

The rug label is `MDD < -theta` **OR** `Idle > Delta_t`, where Idle is
*trading inactivity exceeding 80% of token lifetime*.

**"Lifetime" is only knowable ex post.** A token alive for 3 days and one alive
for 3 months have different denominators, and that denominator is not available
at the 5-minute prediction point. If lifetime is computed over the full
observation window, the label encodes information from after the prediction
horizon.

This may be handled correctly in the full text — the fetched sections do not
settle it. **It is the first thing to check in a clean-room design, because if
it leaks, MCC 0.3947 is an upper bound and the true figure is lower.**

## 98.4 W3 — a 120x selection step that is not explained

The dataset is described as **6.4M tokens**. The PumpFun evaluation set is
**53,546** (43,835 + 9,711). That is a **~120x reduction** and the filtering
rule is not visible in what was fetched.

Selection of that magnitude can create the result on its own — it is exactly
the shape of research/89-yesterday-does-not-pick-a-side.md's dropped-holiday problem, where an innocuous-looking
completeness filter silently changed what "consecutive" meant. **Any clean-room
build must reproduce the inclusion rule explicitly, or it is measuring a
different population.**

## 98.5 W4 — it predicts WHETHER, never WHEN or HOW FAR

The model outputs rug / not-rug over a 1-hour horizon. A trading system needs
three things it does not provide:

1. **Time-to-rug distribution** — the exit is a race; "will rug within an hour"
   does not say whether you have 4 minutes or 55.
2. **Max multiple before the rug** — the gate number from research/97-memecoin-scoping.md §97.3.
3. **Fill-ability at exit** — a 99% liquidity drop means the exit is worthless
   *at exactly the moment you need it*.

The authors are explicit that returns are out of scope. That is a legitimate
scope choice, and it means **the paper cannot be cited as evidence the strategy
is profitable.** It is evidence one classification problem is tractable.

## 98.6 W5 — cross-platform collapse is probably also cross-TIME collapse

MCC going to ~0 or negative across platforms is strong evidence of narrow
domain fit. Memecoin market structure changes faster than platform identity
does — launch tooling, bundling, fee regimes. **A model that will not transfer
from Raydium to PumpFun should not be assumed to transfer from March to
September.** The paper's own rolling CV partly addresses this; the cross-platform
result suggests it is a live risk anyway.

research/08-crowd-dynamics-variance-and-decay.md's standing adjustment applies with extra force: **assume live edge
~75% of backtest** — and that number was calibrated on equities, not on an
adversarial launch market.

## 98.7 W6 — the adversary reads the paper too

Every published rug-detection feature set becomes a specification for evading
it. Contract-level heuristics (mint authority, LP burn) were the Ethereum
generation and are now largely defeated; the paper says Solana rugs are
"liquidity manipulation and social dynamics" precisely because the earlier
surface closed. **A behavioural detector published in August 2026 has a
half-life**, and research/08-crowd-dynamics-variance-and-decay.md's decay/crowding literature is the right frame for
estimating it.

## 98.8 What this means for the build order

Nothing here says do not build. It says what the build must establish
independently, none of which the paper supplies:

| must measure | why |
|---|---|
| **P(3x before rug)** | the gate (research/97-memecoin-scoping.md §97.3); paper is silent |
| **time-to-rug distribution** | decides whether an exit is physically possible |
| **exit slippage at the pull** | 99% MDD means the quote vanishes when you need it |
| **whether `Idle` leaks** | if it does, MCC 0.39 is an upper bound |
| **the 6.4M -> 53K inclusion rule** | otherwise a different population |

And the licence (CC BY-NC, research/97-memecoin-scoping.md §97.7) means the clean-room path is:
implement the **method** from the description, on **independently pulled data**.
That is legitimate and is the reason to do the dissection first.
