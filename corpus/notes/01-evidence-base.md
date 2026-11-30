# 1. Evidence Base — what the data says about day trading as an activity

## Retail day-trader outcomes

The foundational empirical result is Barber, Lee, Liu & Odean, *Do Individual Day
Traders Make Money? Evidence from Taiwan* — a full-population study using exchange
records rather than a broker sample:

- **84.3%** of ~360,000 day traders lost money.
- Median return approximately **−8.7%**.
- Heavy day traders showed positive *gross* performance but negative *net* — the
  entire gross edge was consumed by fees and transaction costs.
- Light/occasional day traders were negative even **before** costs.
- **No evidence of learning**: performance did not improve with experience for the
  large majority. A small persistent-skill tail does exist and is genuinely
  profitable, but it is a few percent of participants.

This is the single most important prior for the whole project. The cost channel —
not stupidity, not bad predictions — is what turns a roughly break-even gross
activity into a reliably losing net one.

A more recent arXiv treatment, *Retail Trader's Ruin: An Anatomy of Popular Signal
Failure* (arXiv:2607.20093), examines why popular retail signals fail specifically,
and reinforces the cost-and-overtrading diagnosis into the commission-free era.
arXiv:2509.16616 (*Learn to Rank Risky Investors*) approaches it from the other side —
predicting which retail traders will lose — which is itself evidence that retail
loss is systematic and forecastable rather than random.

## Prop-firm evaluation economics

Numbers here come from industry/vendor reporting rather than peer review, so they
are **lower-confidence** than the academic results above and are flagged as such.
The most-cited independent dataset is FPFX Technologies' 300,000+ account study
reported by Finance Magnates (Sept 2024):

- ~**94%** of challenge purchasers fail to complete the evaluation phases.
- ~**7%** of all challenge purchasers ever receive a payout.
- Of those who do get funded, roughly **45%** receive at least one payout.
- Average payout ≈ **4%** of nominal account size.
- **~70% of failures are drawdown-limit breaches, not failure to reach the target.**

That last line is the most decision-relevant statistic in the entire research file,
and it is independently reproduced by simulation in `05-topstep-constraints.md`.

Note the business-model asymmetry: an evaluation programme's revenue is challenge
fees. This does not make the programmes fraudulent — the payouts are real and the
cited study shows successful traders earning ~4x their fee outlay — but it does mean
**the rule surface is calibrated to be difficult**, and should be modelled as an
adversarial constraint set rather than a neutral one.

## How to read this against the project goal

None of the above says "do not build the bot." It says the bot's objective function
must be *survival under a drawdown constraint*, and its most reliable edge is
*cost and risk control*, because:

- The cost drag is certain, large, and controllable.
- The directional edge is uncertain, small, and mostly illusory (see `03`).
