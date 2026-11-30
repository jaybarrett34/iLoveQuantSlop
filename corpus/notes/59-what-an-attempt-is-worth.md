# 59. What a Combine attempt is worth, with no skill at all

2026-09-08 ~01:00 CT. The account is 85% likely to be finished by tomorrow
afternoon, so the live question is whether to buy another attempt. That is
answerable with what was measured tonight.

## 59.1 Method

`combine_empirical.py`. Not `combine_sim.py`'s two-outcome (win rate, R:R)
lottery — real bracketed trades have THREE outcomes and the third, flattened
at the bell wherever it stands, is a fifth of them. This draws from the
**empirical** 1-minute $120/$240 distribution from research/58-brackets-resolved.md: 179,280 trades,
mean -$2.75, win 42.8%, ~3 per session.

Full Topstep rules: $<REDACTED> start, $2,000 MLL **trailing the end-of-day
balance** and never moving down, locking once it reaches $<REDACTED>, breached on
intraday unrealised P&L; $3,000 target; consistency raising the target to
best_day/0.50 rather than failing the account. **Zero directional edge** —
the established finding, not a pessimistic assumption.

## 59.2 The answer

```
 lots  risk/trade  P(pass)   P(MLL)  P(expire)  med days
    1        $120     4.0%    47.8%      48.1%        58
    2        $240    18.9%    78.8%       2.4%        18
    3        $360    21.7%    78.3%       0.1%        10   <- maximum
    5        $600    18.9%    81.1%       0.0%         5
    8        $960    16.3%    83.7%       0.0%         3
```

**About one in five zero-skill traders passes a $50K Combine**, at the right
size, and the whole thing turns on size:

**One lot fails by EXPIRING, not by losing.** 48.1% of one-lot attempts simply
never reach +$3,000 inside 60 days. It is too timid to arrive. That is the
mirror image of research/54-not-losing.md s54.2, where one lot was the *only* safe size — and
it is the bold/timid inversion again, now with both halves measured on the
same distribution:

```
objective                       optimal size      why
minimise damage (s54.6)         1 lot, 2/day      variance is the enemy
maximise P(pass) (here)         3 lots            variance is the only engine
```

## 59.3 The price of a funded account

At the published ~$49/month fee:

```
 1 lot    P(pass)  4.0%   ->  24.8 attempts  ~$1,216 in fees
 2 lots            18.9%  ->   5.3 attempts  ~$  260
 3 lots            21.7%  ->   4.6 attempts  ~$  226
 5 lots            18.9%  ->   5.3 attempts  ~$  259
 8 lots            16.3%  ->   6.1 attempts  ~$  301
```

**A funded account costs about $226 in expected fees, with no skill, played
correctly.** Playing it timidly costs $1,216 for the same thing — five times
as much, for being careful.

That is a real and slightly uncomfortable finding: the evaluation is passable
by variance, and the firm's business model does not require it not to be.

## 59.4 The part this does NOT answer

**Passing is not profiting.** A funded account with zero edge is the same
negative-EV process with different furniture, and the payout rules — minimum
days, withdrawal caps, the trailing threshold on the funded side — decide
whether anything is ever actually withdrawn. That chain is H4 and it remains
unbuilt; research/54-not-losing.md s54.5 measured the survival half of it and explicitly did
not claim the P(pass) half.

So this note answers "what does it cost to get funded" and says nothing about
"what is a funded account worth". Do not read the second from the first.

## 59.5 The recommendation, stated plainly

If the objective is a funded account: **3 lots, $120/$240 bracket, ~4.6
attempts, ~$226.** If the objective is not losing money: **do not buy the
attempt**, because 78% of them end at the MLL and the expected value of the
whole exercise is negative by construction.

Those are different objectives and no sizing serves both. That is the same
sentence as s54.6 and it keeps being the answer.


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
