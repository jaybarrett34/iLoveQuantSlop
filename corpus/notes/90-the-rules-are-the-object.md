# 90. The rules are the object — a required-edge frontier

2026-09-09. The user's idea: run the experiment against the PROP FIRM RULES
rather than against the market. It is the right instinct and it follows from
research/87-geometry-is-frequency.md and /89. If E[gross] = 0 for every bracket and 14,868 trials found no
direction, then the market contributes nothing to the outcome distribution —
which is set entirely by the rule geometry and the betting policy. The rules
are the only remaining object with exploitable structure.

`rule_frontier.py`. Not the DSR family: this is a parameter search against a
simulator we specify, not a hypothesis about the market. PROJECT_TRIALS stays
14,868.

## 90.1 The pre-registered ordering, confirmed

Static needs least edge, trailing needs most. Written before running.

| rule set | P(door) at 0 edge | required edge |
|---|---|---|
| $25K Static (Labs) | 28.8% | below the sweep |
| XFA (funded) | — | below the sweep |
| $50K Combine (trailing) | 16.8% | **+$0.75/trade** |

`-> CONFIRMED`. The reason is structural: a fixed floor never ratchets, so
every attempt gets the full $1,000 of room, while the trailing floor converts
each good day into floor you must re-earn (61% of its failures are MLL
breaches). The $50K's 16.8% at zero edge reproduces the known 16.9%, and
$85/0.168 = $506 reproduces the E[cost to pass] already on record. The engine
is calibrated.

## 90.2 Two model errors, each of which reversed the answer

**v1 paid out the CAP.** Any pass was credited $2,000. Every product came out
+EV at zero edge — i.e. prop firms are a giving operation. You do not withdraw
the cap; you withdraw `min(cap, profit you actually earned)`.

**v2 still paid CASH for passing an evaluation.** It does not. Passing a
Combine pays you a FUNDED ACCOUNT, where the money must be earned again
against a fresh floor; the Combine's $3,000 is simulated and you never receive
it. Fixed by valuing the funded account first (`xfa_lifetime()`, run to death,
withdrawals reduce the balance while the floor stays put) and chaining it in as
the evaluation's reward. A funded account is worth **$847.58** at zero edge —
not the $1,800 v1 implied. That single change moved the $50K from +$115.84 to
**-$40.78** at zero edge.

Both errors shared a shape: **crediting money that was never paid.**

## 90.3 The finding, and it is not about rule selection

Panel A: at zero edge the evaluation door opens 17-29% of the time. That is why
these products feel beatable — the door is not the constraint and never was.

Panel B: the payout is capped by profit that must actually exist. At zero edge
that profit is negative by exactly the fee.

**Rule choice moves the required edge. It never moves it to zero.**

## 90.4 What is NOT established, stated plainly

The Static and XFA rows still sit above zero at zero edge. **That is a model
defect, not a finding, and it is not being reported as one.** Topstep sells
these products profitably, so a zero-edge trader cannot be +EV on them.
`xfa_lifetime()` models the MLL and the balance-reducing withdrawal but NOT
payout eligibility — minimum winning days, the consistency ceiling on a
payout, or the buffer that must be left in. Every one of those only ever
reduces E[cash], so the true values are below these and the required edges are
above them. **Read the ordering, not the levels.**

## 90.5 A process failure worth recording

Twice in this file a hardcoded summary line contradicted the numbers printed
directly above it — "Every required edge above is POSITIVE" printed beneath a
table of negative ones. Both times the conclusion was typed while writing the
module, before the data existed, and never re-checked against output.

The fix was to derive the closing text from `reqs` rather than assert it, and
to keep the pre-registration check (`CONFIRMED` / `DOES NOT MATCH — check the
sim`) that caught the first bad run. Same class as research/78-the-visual-guide.md and research/89-yesterday-does-not-pick-a-side.md §89.8:
**an artefact produced and not read.** The guard has to be in the code, because
the author is the one who will not look.

---

## 90.6 CORRECTION — the XFA payout rule I never read

2026-09-09, prompted by "what is the profit target in the 50K, and what does
that mean for XFA?" Two errors, and the second is the one §90.4 was groping at.

**Error 1 — the cap.** I used $2,000. research/05-topstep-constraints.md §5.3
(help.topstep.com/en/articles/8284215) gives **$5,000** on the Standard door
and **$6,000** on Consistency.

**Error 2 — and this is the constraint that matters.** The Standard door pays
**at most 50% OF BALANCE**. You cannot withdraw what you have not doubled. To
take $2,000 out you must first build a **$4,000 balance from $0 against a
$2,000 floor** — at zero edge that is P = 2000/(2000+4000) = **1/3**, not a
formality. §90.4 said "the buffer you must leave is not modelled, and it only
ever reduces E[cash]." That was right, and this is it, named.

Revaluing a funded XFA at zero edge:

| model | E[lifetime cash] |
|---|---:|
| cap $2,000, withdraw 100% of balance | $882.83 |
| cap $5,000, withdraw 100% of balance | $906.67 |
| cap $5,000, withdraw **50%** (correct) | **$710.20** |

The prize is 22% smaller, so every evaluation that pays out in it gets harder:
the **$50K Combine's required edge moves +$0.75 -> +$1.25/trade**
(= +$7.50/day, +$158/month). The $25K Static still reads +EV at zero edge and
remains a flagged model defect, though the gap narrowed from +$110 to +$64.

## 90.7 A registry bug this question caught

`oco.ACCOUNTS[90000004]["pass"]` was **$<REDACTED>**. It should be **$<REDACTED>** —
`combine_sim.TARGET` is $3,000 on a $<REDACTED> start, verified against
help.topstep.com/en/articles/8284197 on 2026-08-26. The original entry said
53,000; I overwrote it with 52,000 on 2026-09-08 while adding the derived
floor, with no justification and no note. Corrected, with the provenance in
the code this time.

## 90.8 What the chain actually costs, on the live account

90000004, balance $<REDACTED>:

    floor  $<REDACTED>     room  $943.90
    pass   $<REDACTED>     need  +$4,056.10
    room : need = 1 : 4.3
    P(pass before floor), zero edge = 18.9%   (14.6% if the $252.50 is profit)

    chained value = P(pass) x E[XFA] = 0.189 x $710.20 = $134.07

**The structure, stated plainly:** you earn $3,000 that is simulated and never
becomes yours, to win the right to build $4,000 of real balance from $0 against
a $2,000 floor, in order to withdraw half of it, times 0.9. The Combine target
is not a target. It is an entry fee paid in P&L instead of dollars.
