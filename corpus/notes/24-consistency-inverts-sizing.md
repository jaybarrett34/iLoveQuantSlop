# 24. The Consistency Rule Inverts the Sizing Decision — ❌ RETRACTED

> ## ⛔ THIS NOTE'S CONCLUSION IS WRONG. See §24.7.
>
> It claimed 1 contract is optimal for P(paid). A full-path simulation
> (`payout_lab.py`) says the opposite: larger size is better, in BOTH the
> consistency-only and the both-paths regime. Two compounding errors, detailed
> in §24.7. The reasoning below is kept because the *mechanism* it describes is
> real — it was just applied to the wrong account.


Prompted by an offhand remark — *"maybe the strategy is so accidentally
successful we lose because we can't keep 40% consistency"* — which turned out to
identify a failure mode invisible to every calculation in this project so far.

## 24.1 The joint objective nobody was optimising

Everything up to now maximised **P(pass the Combine)**. But passing is not
getting paid. The Express Funded Account requires **largest single day ≤ 40% of
total net profit** before you can withdraw.

Simulated from the actual daily P&L distribution of the candidate:

| Size | P(pass) | P(40% rule ok) | **P(BOTH)** |
|---|---|---|---|
| **1 contract** | 29.2% | **73.2%** | **21.4%** ← optimal |
| 2 contracts | 61.8% | 25.8% | 15.9% |
| 3 contracts | 75.5% | 11.4% | 8.6% |

Going 1 → 3 contracts:
- P(pass) **2.6× better**
- P(40% ok) **6.4× worse**
- **P(paid) 2.5× worse**

## 24.2 Why

Bigger size does not change *which* days are good — it scales them. So the
largest day scales too, **and its share of total profit rises**, because you
reach $2,000 in fewer days.

> **Fast passes are concentrated passes, and concentrated passes cannot be
> withdrawn.**

Median largest-day share: **31%** at 1ct, **48%** at 2ct, **62%** at 3ct. The
40% threshold sits right between 1 and 2 contracts.

## 24.3 Which rule actually binds

| Rule | Threshold | Binding? |
|---|---|---|
| Combine 50% (best day ≤ $1,000) | $1,000 | **No.** Only 0.18% of days exceed it at 1ct — ~1 in 564 sessions |
| **XFA 40% (largest day ≤ 40% of total)** | 40% | **Yes** — and it lives *downstream* of passing |

The dangerous one is the second, because **you discover it after you have
already "won".** A strategy can clear the Combine and then be unable to
withdraw a cent.

## 24.4 What this changes

`14` §14.2 concluded the clock was binding and therefore *size up* (~$80–100 per
trade). `19` and `20` refined that against P(pass). **All of it optimised the
wrong objective.**

Against P(paid), **1 contract is optimal** — and by a wider margin than the
pass-rate analysis suggested it lost. The `STRATEGY_SPEC.md` "1 contract,
always" rule was already correct, but for the wrong reason: I justified it on
survivability, and its real justification is the consistency constraint.

**This is the third time in this project that a change of objective function
reversed a conclusion:**

1. t-statistic → P(pass): sizing advice inverted (`19`)
2. P(pass) with a bug → P(pass) with the floor enforced: sizing inverted again (`20`)
3. P(pass) → **P(paid)**: sizing inverted a third time (here)

The lesson is not about sizing. It is that **the objective function has been the
single largest source of error in this project — larger than any modelling
choice, any statistical test, and any data bug.** Each time, the analysis was
competent and the target was wrong.

## 24.5 Practical consequences

1. **1 contract, always.** Now doubly justified.
2. **A "great" day is a problem, not a win.** If a single session produces a
   large share of cumulative profit, the payout clock effectively resets — you
   need more small green days to dilute it.
3. **Track largest-day share as a live metric**, not a post-hoc check. It should
   sit in the same dashboard as equity and room.
4. **Do not celebrate a fast pass.** A Combine cleared in eight days is
   *worse* than one cleared in thirty, because the fast one almost certainly
   violates the 40% rule downstream.

## 24.6 Caveat

This assumes XFA daily P&L is distributed like Combine daily P&L, which is
reasonable (same strategy, same instrument) but untested. It also uses
bootstrapped daily P&L from the explore tranche, so it inherits every caveat
attached to the candidate itself. The *direction* of the effect is robust — it
follows from arithmetic, not from the edge being real — but the exact
percentages are not.

---

## 24.7 ❌ RETRACTION — two compounding errors

`payout_lab.py` models the whole chain (Combine → XFA → withdrawal) instead of
bolting a consistency check onto the Combine path. It reverses the conclusion:

| Policy | P(paid), both paths | EV | P(paid), consistency-only | EV |
|---|---|---|---|---|
| flat 1 ct | 21.2% | $79 | 11.8% | $70 |
| flat 3 ct | 45.8% | $336 | 29.9% | $557 |
| **flat 5 ct** | **49.3%** | **$584** | **36.1%** | **$1,037** |

**Larger size wins in both regimes.** Not marginally — EV is 7–15× higher.

### Error 1 (the fatal one): wrong account

I applied the 40% rule to the **Combine's** daily P&L path. But the XFA is a
**separate account that starts at $0**. You trade it fresh. The Combine's
concentration does not carry over at all, so the entire §24.1 table was
measuring a constraint that does not apply where I applied it.

### Error 2: I ignored half the rulebook

The XFA offers **two** routes to withdrawal:

| Route | Requirement |
|---|---|
| Consistency | 3+ days traded **and** largest day ≤ 40% of total |
| **Standard** | **5 winning days of $150+** — *no consistency requirement at all* |

I modelled only the first. A concentrated strategy simply takes the standard
route. I had this in `research/05-topstep-constraints.md` §5.3 and did not apply it.

### What survives

The *mechanism* in §24.2 is real: bigger size raises the largest day's share of
total profit. It is just not binding, because (a) it applies to a fresh account
and (b) there is a second door.

**§24.5's practical advice was therefore wrong.** A fast pass is not a problem.
A big day is not a problem. Do not track largest-day share as a live metric in
the Combine — it is measuring the wrong account.

### The meta-lesson, now with a fourth instance

§24.4 said the objective function was the largest source of error in this
project and listed three reversals. **This note is the fourth**, and it is worse
than the others because I wrote the meta-lesson *in the same note* where I made
the mistake. Knowing the failure mode did not prevent it.

The specific trap: I modelled a rule I had correctly documented, against the
wrong entity, and never checked the model against the source. `research/05-topstep-constraints.md` §5.3
contained the refutation the whole time.

**Standing rule going forward: any objective-function change must be validated
against the primary rule source before any conclusion is drawn from it.** Not
after.

## 24.8 Where sizing actually stands now

`payout_lab.py` is the current best model, and it says larger is better —
but note it reversed the direction once already, so treat it as provisional.

Two things still argue for restraint that this model does **not** capture:

1. **Survivability of the measurement phase.** At 1 contract a 500-point
   adverse move kills you; at 5 it is 100 points, against a ~157-point daily
   sd. The sim prices ruin, but it assumes the edge is real — and the edge is
   ~30–40% likely (`STRATEGY_SPEC.md`).
2. **You are buying information, not P&L, for the first 60 fills.** Size
   converts information-buying into gambling.

So `STRATEGY_SPEC.md` keeps **1 contract during measurement** — justified on
survivability and information-buying, *not* on the retracted consistency
argument. Revisit size only after slippage is measured.
