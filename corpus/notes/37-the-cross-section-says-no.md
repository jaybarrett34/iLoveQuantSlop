# 37. The cross-section says no

2026-09-01. Asked to pick 20 stocks fitting the algorithm's profile and apply
it. The answer is unambiguous and it is the most important result this
project has produced since research/32-exit-slippage-was-never-measured.md.

**Topstep is futures-only — none of this is tradeable on that account.** It
was worth doing anyway: research/03-modeling-approaches.md §3.1 named the core handicap of the futures
work as having no cross-section, and 20 names is the first one we have had.

## 37.1 Selection was on the PROFILE, never on results

Screened 30 liquid candidates on 60 days of 5-minute RTH bars, ranked on
three properties the rule actually needs — dollar volume (cost), how often a
bar exceeds 1.5x its trailing 12 (the trigger must fire), and median
60-minute move relative to assumed cost. The top 20 by that score were then
tested. **The screen never sees P&L**, so this is not selection on outcome.

## 37.2 Result: 20 for 20 against

```
sym     trades  mean bps       t   win%      sym     trades  mean bps       t
LCID       443    -17.44   -0.50  46.5%      SOFI       272     -5.66   -1.15
SMCI       246     -5.36   -0.59  47.2%      QCOM       244    -12.44   -2.48
MSTR       258      0.27    0.04  48.4%      SHOP       317     -5.12   -1.15
MU         163    -20.01   -2.04  40.5%      CRWD       251    -17.93   -3.81
COIN       318    -10.72   -1.66  45.9%      PLTR       214     -6.91   -1.14
ARM        278     -2.92   -0.40  50.4%      TSLA       193     -8.93   -1.81
DELL       258     -0.50   -0.07  44.6%      AVGO       211     -1.56   -0.37
RIVN       386     -5.51   -1.10  47.9%      UBER       265     -3.58   -0.89
INTC       141    -14.64   -1.52  39.7%      F          388     -3.89   -1.41
AMD        215     -9.51   -1.39  45.1%      META       240    -10.55   -2.74

POOLED: n=5,301   mean = -7.93 bps   t = -2.51
best single name: MSTR, t = 0.04   (ceiling for max of 20 trials: 2.45)
```

**Not one name is positive at any meaningful t.** The best of twenty sits at
t=0.04 — indistinguishable from zero — against a noise ceiling of 2.45 that a
genuinely null process would be *expected* to beat. Four names are
significantly negative.

## 37.3 It is not a cost problem

```
GROSS, zero cost assumed:  n=5,301  mean = -2.93 bps  t = -0.93
NET of 5 bps:                       mean = -7.93 bps  t = -2.51
```

Even with **no execution cost at all** the rule loses money. So this is not
research/34-crypto-branch-scoping.md's cost wall in another outfit — the signal itself is not there.

## 37.4 Four independent lines now agree

1. **Cross-instrument futures** (research/36-volume-decomposed-and-the-news-filter.md §36.1): positive on MNQ, negative
   on MES, MYM and M2K over the identical window.
2. **Volume decomposition** (§36.2): the directional effect exists only in
   the 1.5–2.0 band and vanishes at 2.0–3.0 and >3.0. Non-monotonic, which a
   real mechanism should not be.
3. **This cross-section**: 20 names, all non-positive, negative even gross.
4. **The original number**: t=2.18 on MNQ, below the ~3.4 ceiling for the
   trials spent (research/28-search-exhausted.md).

Each was survivable alone. Together they say the same thing, and the honest
conclusion is that **the MNQ result is overfitting, not a discovered effect.**
That was always the null hypothesis (research/03-modeling-approaches.md §3.1's anchor paper) and
nothing has displaced it.

## 37.5 The tempting mistake, named so it is not made

The stock results are *consistently* negative, which invites: "so invert it —
fade volume spikes instead of following them." Short-term reversal in
equities is a real documented phenomenon, so the story even sounds good.

**Do not.** Inverting a rule after seeing it lose is the same act as fitting
it in the first place, on the same data, with the sign flipped. It is not
independent evidence; it is the mirror of a result already used. Written as a
hypothesis, tested only on data not yet touched:

> **H3.** On liquid US equities, a >1.5x same-session volume bar is followed
> by MEAN REVERSION over the next 60 minutes, not continuation.
>
> **Test.** Pooled t across >=20 names, one-sided, on bars after
> 2026-09-01 only. **Decision:** p < 0.01 AND n >= 2,000 trades AND the
> effect must survive a realistic measured cost, not an assumed 5 bps.
> **Stop rule:** if not reached by 2027-03-01, report underpowered.

## 37.6 What this does and does not change

**Does not change:** the live bot. The frozen spec stays frozen and keeps
running. Its purpose was never to be the winning strategy — it is the
instrument for measuring live execution cost, and that measurement (1 of 60
fills) is the only question the account can still answer. Changing the rule
now would destroy the only clean thing we have.

**Does change:** what we should say the project has found. As of today the
correct summary is *"no edge established, and four independent tests now
point the same way."* Any future write-up should lead with that rather than
with the MNQ t-statistic.

The apparatus works. It found nothing, repeatedly, and then it found the
reasons why. That is the result.
