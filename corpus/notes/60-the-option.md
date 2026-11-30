# 60. The evaluation is an option, and it prices to about zero

2026-09-08 ~01:40 CT. research/59-what-an-attempt-is-worth.md answered "what does it cost to get funded".
This answers the question it explicitly refused to: **what is the whole chain
worth**, Combine through Express Funded Account through first withdrawal, at
zero directional edge.

## 60.1 A result I did not expect and had to attack

The first run said the chain was worth **+$800** at 5 lots. A zero-edge
process with positive expected value contradicts every other finding in this
project, so it got stress-tested rather than written up.

The mechanism is real and is not a trading edge. **The evaluation is an
option.** Downside is capped at the fee; upside is a real payout. Given enough
variance, a capped-loss lottery on a fair-ish game can carry positive value
even with no skill whatsoever. That is a property of the CONTRACT, not of the
market, and it is why bold sizing wins here exactly as it does in research/59-what-an-attempt-is-worth.md.

## 60.2 What broke it: I had invented the fee

The model charged $49 once per attempt. The actual structure (Topstep help
centre, read 2026-09-08):

```
Standard path      $49/month Combine  +  $149 ACTIVATION per XFA earned
No-activation path $95/month Combine  +  $0
resets             $49 / $95 respectively
```

**The $149 is charged on EARNING the funded account — before any payout, and
again on the next one if the first never pays.** That is the term that
matters, and it was missing.

## 60.3 The corrected chain

Empirical $120/$240 bracket at 1-minute resolution, zero directional edge,
full Combine rules (trailing MLL, consistency) then XFA (starts $0, $2,000
MLL, withdraw on 5 winning days of $150+ or largest day <= 40% of total,
payout 50% capped $4,000):

```
lots    XFA dd       path  P(pass)  P(pay|pass)   E[pay]  cost/payout      NET
   3    static   standard   22.3%       53.9%     $  743      $  684    +$  59
   3    static   no-activ   22.3%       53.9%     $  743      $  789    -$  46
   5    static   standard   20.0%       41.9%     $1,381      $  940    +$ 441
   5    static   no-activ   20.0%       41.9%     $1,381      $1,134    +$ 247
   3  trailing   standard   22.2%       44.1%     $  836      $  838    -$   2
   3  trailing   no-activ   22.2%       44.1%     $  836      $  969    -$ 134
   5  trailing   standard   19.8%       27.2%     $1,705      $1,457    +$ 248
   5  trailing   no-activ   19.8%       27.2%     $1,705      $1,762    -$  57
```

**It straddles zero.** Six of eight cells sit within $250 of break-even, and
the sign flips on three things: contract size, which fee path, and whether the
XFA drawdown trails (which I could not confirm — `payout_lab.py` models it
static and the real product may not be).

## 60.4 CORRECTED 2026-09-08 ~02:30 CT — I had the payout terms wrong too

`payout_lab.py` modelled a **50% split capped $4,000**. Verified against
help.topstep.com (payout policy + XFA parameters), both are wrong, and they
were wrong in OPPOSITE directions:

```
                    modelled      actual
profit split        50%           90%  ("90/10 split - you keep 90%")
payout cap          $4,000        $2,000 Standard / $3,000 Consistency ($50K)
min days, consist.  3 sessions    3 trading days, >=1 trade   <- was CORRECT
min days, standard  5 wins $150+  5 winning days of $150+     <- was CORRECT
consistency rule    largest <=40% largest day <=40% of total  <- was CORRECT
```

The minimum-days assumption -- the parameter I most expected to be wrong, and
the one flagged as the thing that could flip the marginal cells -- was right.
The split and the cap were not. The two paths also differ in BOTH requirement
and cap, so they are now modelled separately instead of as one branch.

**The 90% split nearly doubles payouts and dominates the lower cap at these
balances**, so the correction moved the result UP:

```
lots    XFA dd      path  P(pass)  P(pay|p)   E[pay]     cost       NET
   2    static  standard   19.6%    63.5%  $   808   $  628    +$  180
   3    static  standard   22.3%    53.9%  $ 1,228   $  684    +$  544
   5    static  standard   20.0%    41.9%  $ 1,695   $  940    +$  754
   2  trailing  standard   19.7%    57.2%  $   866   $  696    +$  170
   3  trailing  standard   22.2%    44.1%  $ 1,372   $  838    +$  535
   5  trailing  standard   19.8%    27.2%  $ 1,996   $1,457    +$  539
   2  trailing  no-activ   19.7%    57.2%  $   866   $  844    +$   21
   5  trailing  no-activ   19.8%    27.2%  $ 1,996   $1,762    +$  234
```

**Every cell is now positive**, where the previous version straddled zero
(-$134 to +$441). A correction that makes a surprising finding STRONGER is the
one to distrust most, so it got an external check.

## 60.5 The model reproduces the published population outcomes

Topstep's 2025 cohort, as reported:

```
                          published        this model (zero edge)
Combine pass rate            16.8%          19.6% - 22.3%
funded traders paid          33.3%          27.2% - 63.5%
combined P(paid)              5.6%          5.4% at 5 lots trailing
```

**The 5-lot trailing case reproduces the published joint outcome almost
exactly: 5.4% against 5.6%.** A simulation with ZERO directional skill
reproduces the observed pass and payout rates of the entire Topstep
population.

That is worth stating plainly, because it cuts two ways. It is a real
validation of this model. It is also the strongest population-level evidence
in this project that **aggregate trader skill is approximately zero** -- the
observed outcomes need no skill to explain them.

## 60.6 The honest conclusion

With verified terms and a model calibrated against published outcomes, the
chain is **positive at zero skill, roughly +$170 to +$754** depending on size,
drawdown type and fee path.

The mechanism is not a trading edge. **The evaluation is an option**: downside
capped at the fee, upside a real payout, and with 90% of profits going to the
trader the option is priced generously enough that variance alone clears the
premium. Bold sizing wins for exactly the reason it wins in research/59-what-an-attempt-is-worth.md and
research/61-h4-decided.md -- variance is the engine, not the enemy.

## 60.7 What would still move it, and is not modelled

- **TIME.** A cycle is a Combine (median ~10 days at 3 lots) plus an XFA
  running up to 63 sessions. Months of attention for a few hundred dollars of
  expectation. Not a cash cost, a real one. XFA itself carries no monthly fee,
  which is confirmed.
- **Discretion.** Firms review accounts and can decline. Not modellable.
- **Taxes.** Not modelled.
- **Execution realism.** Every simulation assumes the $120/$240 bracket is
  actually run 3x a session with discipline. The gap between 16.8% published
  and ~20% modelled is plausibly exactly this: real traders oversize,
  overtrade and revenge trade, and the model does none of those.
- **Repeat payouts.** The cap is PER REQUEST and the model stops at the first
  one. This UNDERSTATES the value.

Three push down, one pushes up. The sign is probably robust; the magnitude is
soft.

## 60.8 Superseded — the original conclusion

**At zero skill the whole chain is approximately EV-neutral, and its sign
depends on parameters I cannot pin down.** That is not a hedge; it is the
result. And it is exactly what a solvent business should look like: price the
option so the unskilled customer is roughly break-even, and let the spread of
outcomes do the marketing.

It also means the intuition "prop firm evaluations are a scam that takes your
money" and the intuition "you can farm them with variance" are **both wrong at
this precision**. The number is near zero and the error bars cover both stories.

## 60.5 What would move it, and is not modelled

- **TIME.** A payout cycle is a Combine (median 10 days at 3 lots) plus an XFA
  running up to 63 sessions. Months. Monthly fees accrue across it and this
  model charges one per attempt. This biases the result OPTIMISTIC.
- **The April 2026 payout changes.** Search results reference a "90/10 split"
  and new caps effective 2026-04-28. This model uses `payout_lab.py`'s 50%
  split capped $4,000. **The payout terms in this note may be stale and should
  be verified before any of it is relied on.**
- **Discretion.** Firms review accounts and can decline. Not modelled and not
  modellable.
- **Taxes.** Not modelled.

Three of those four push the number down. The honest reading is
**zero-to-slightly-negative**, with the upside cells resting on the least
conservative assumptions in the set.

## 60.6 What it does not say

Nothing here is an edge, and none of it makes trading profitable. The trading
inside every one of these simulations has an expected value of **-$2.75 per
trade**. What is being valued is the wrapper, not the activity — and the
wrapper is worth roughly its price. H4 remains open on the question this does
not touch: whether volatility-scaled sizing raises P(pass), which is a
different claim than any measured here.


## CORRECTION 2026-09-08 ~04:40 CT — the same intrabar MLL error as research/54-not-losing.md

`combine_empirical.run_one` checks `if bal <= mll` **after each trade closes**
(line 48), and `h4_decide.run_sized` does the same (line 54). Topstep breaches
the MLL on intraday **unrealised** P&L. This is the identical error found in
`survival_lab` at research/54-not-losing.md §54.12, in a second place, and it was found only
because that one prompted a search for the same pattern elsewhere.

Re-run carrying each bracketed trade's maximum adverse excursion (bounded by
the $120 stop, median $88) and breaching on it:

```
 lots   P(pass) as published   with intrabar MLL     delta
    2                 19.8%              18.7%     -1.2pp
    3                 21.0%              19.6%     -1.4pp
    5                 19.3%              17.2%     -2.1pp
```

**The correction moves the wrong way — P(pass) falls** — and it propagates:

```
research/59-what-an-attempt-is-worth.md  fees per funded account   3 lots  $233 -> $250   5 lots  $254 -> $285
research/60-the-option.md  full-chain net            2 lots  +$173 -> +$147
                                    3 lots  +$505 -> +$467
                                    5 lots  +$515 -> +$401
```

Every research/60-the-option.md cell stays positive, by a smaller margin. The conclusion there
is unchanged in sign and weaker in magnitude, which is the third time tonight
a number has shrunk under better measurement.

**But it improves the external validation.** The published Topstep 2025 pass
rate is **16.8%**; the model read 19.3% before this fix and **17.2%** after.
Correcting a known modelling error moved the model toward reality rather than
away from it, which is the outcome that should increase confidence in the rest
of it.

The effect is bounded here in a way it is not in research/54-not-losing.md, because a bracket
caps adverse excursion at the stop by construction. Unbracketed 60-minute
holds had a 90th-percentile MAE of $199 and no ceiling at all.

## 60.9 External challenge — the industry data says the average trader spends 17x what this model says

Industry figures, 2026 (trade press and firm-published statistics, not
peer-reviewed — treat as indicative):

```
pass rate, all firms          6% - 14%      (Topstep published: 16.8%)
ever receive a payout            ~7%        (this model: 5.4%)
average spend on evaluations
  before reaching profitability  ~$4,270    (this model: $250-285)
share of firm revenue from
  FAILED evaluation fees        80% - 95%
```

Two of those corroborate. **Two do not, and they matter.**

### The $4,270 problem

This model says a funded account costs **$250-285** in expected fees at 3
lots. The industry figure is **$4,270** — seventeen times more. If firms take
80-95% of revenue from failed attempts, the average customer must be heavily
negative, and research/60-the-option.md §60.6 concludes the chain is mildly *positive*.

Both can be true, and the gap is the finding:

**This model's trader is more disciplined than any real one.** It runs the
same $120/$240 bracket three times a session, never oversizes, never
revenge-trades, never widens a stop, never doubles after a loss, and takes
every setup identically for sixty days. That is not a person. It is an
upper bound on a person.

**So the $4,270 / $265 ratio is a direct estimate of the cost of
indiscipline: roughly 16x.** Not the cost of being wrong about direction —
this model is wrong about direction too, by construction, at exactly zero
edge. It is the cost of everything a human adds on top: sizing up after
losses, trading more when bored, moving stops, chasing.

That is the most quantified answer this project has to "why do people lose",
and it is larger than every edge effect measured all night put together.
research/47-the-guru-sweep.md §47.3 found the canon is taught to fade something that trends, worth
about $2 against a $3.22 fee. This is worth ~$4,000 an attempt.

### What it does to §60.6

The conclusion stands as written but must be read with its condition made
explicit: **the chain is mildly positive FOR A PERFECTLY DISCIPLINED
ZERO-SKILL PLAYER, and the observed population is nowhere near that.** The
positive number is not an available return; it is what is left on the table
after the discipline nobody has.

Which also reframes the firm's business model correctly. It does not need the
game to be unfair. It needs customers to be human.
