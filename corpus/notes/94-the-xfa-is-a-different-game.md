# 94. The XFA is a different game, and passing fast does not expedite it

2026-09-09. Three questions: must the XFA be traded like the eval; are XFA
"profit days" the same as eval days; and how does passing fast with luck affect
the XFA downstream. Answering with explicit confidence levels, because these
are rule questions where a wrong answer costs money.

## 94.1 DOCUMENTED (research/05-topstep-constraints.md §5.3, help.topstep.com/8284215)

- XFA **starting balance $0**. Grows from profits only. Up to 5 at once.
- MLL **$2,000 / $3,000 / $4,500 by tier**. Breach closes the account.
- **Standard door** — 5 winning days of $150+; payout <= **50% of balance**,
  cap $5,000.
- **Consistency door** — 3 days traded, largest day / total net <= **40%**,
  cap $6,000.
- Split **90/10** to the trader. Consistency resets after a payout request.
- The Combine and the XFA are BOTH simulated; the XFA pays real money anyway
  (§5.1).

The consistency thresholds differ by stage: **50% in the Combine, 40% in the
XFA** (research/06-bot-architecture.md). They are separate regimes with separate arithmetic.

## 94.2 STRONG INFERENCE, NOT DOCUMENTED — flag before relying on it

**Eval winning-days almost certainly do NOT carry into the XFA.** The XFA opens
at $0 with its own MLL and a different consistency percentage, which is the
signature of a fresh account, and nothing in the corpus records a carry-over.
But the corpus does not record the *absence* either. **Confirm on the dashboard
or with support before planning around it.** This belongs in the same look that
settles the $252.50 MLL and the `[unverified]` $3,000 target (research/93-the-consistency-treadmill.md §93.6).

## 94.3 Do you have to trade it the same way? No.

Nothing in the documented rules ties XFA strategy to eval strategy. Different
balance, different floor, different consistency ratio, different doors. The one
real constraint on changing things is §5.5's prohibited-strategies doc and the
note that **running correlated strategies across multiple XFAs may read as
prohibited** (research/05-topstep-constraints.md §140) — that is about parallel accounts, not about
trading your single XFA differently from your eval.

So yes: the XFA is yours to trade conservatively.

## 94.4 But you can be TOO conservative — the $150 floor is a size floor

The Standard door counts only days of **$150 or more**. That makes it a
constraint on SIZE, which is not obvious and is the answer to "less margin".
MNQ at $0.50/tick:

| size | a $150 day requires | median sessions to first payout | P(die first) |
|---:|---:|---:|---:|
| 1 | **300 ticks (75 pts)** | **256** | 0.00 |
| 2 | 150 ticks | 42 | 0.00 |
| 3 | 100 ticks | 14 | 0.00 |
| 5 | 60 ticks | 14 | 0.02 |
| 10 | 30 ticks | 7 | 0.12 |
| 20 | 15 ticks | 7 | **0.36** |

At one micro you need a 75-point favourable day to register a single qualifying
day, five times. The door stays shut for ~256 sessions — **a year of trading to
reach a first payout, not because you lost, but because you never cleared the
minimum.** Conservative sizing does not fail the XFA; it makes the payout
unreachable in any relevant timeframe.

The other end is the familiar one: at 20 micros the first payout arrives in a
median 7 sessions and **36% of accounts die before it**.

*Caveat:* these were simulated at zero edge with the research/90-the-rules-are-the-object.md XFA model, which
is known to be too generous (the MLL locking at $0 is a ratchet the model does
not penalise). Read the SESSIONS and SIZE columns, which are driven by the $150
rule and the MLL distance; treat the payout magnitudes as unreliable.

## 94.5 The actual answer: passing fast expedites NOTHING

The XFA's clock starts at zero the day it opens. The Standard door needs five
qualifying days *in the XFA*; the Consistency door needs three days traded *in
the XFA*. Neither counter knows or cares whether the eval took 3 sessions or 30.

**Passing fast gets you to the starting line sooner. It does not move the
starting line.**

And passing fast *with luck* is actively worse downstream, because luck means a
concentrated distribution and the XFA's ratio is **stricter than the eval's**:

    Combine consistency ceiling   50% of target
    XFA consistency ceiling       40% of net

A trader whose eval was carried by one or two outsized days has, by
construction, the habit the XFA penalises harder. Worse, research/05-topstep-constraints.md §77 records
that in the Combine **best days lock daily at 15:10 CT and losing days do not
reset them** — a big day is permanent, not something a quiet week dilutes. If
the XFA behaves the same way (not documented, see 94.2), a single lucky day
early in an XFA sets a floor on total net you must then climb to: net >= L/0.40
= 2.5L, i.e. **$1.50 of extra work per $1 of luck** (research/93-the-consistency-treadmill.md §93.2).

So the honest downstream summary: the fastest, luckiest pass produces the
XFA that is hardest to withdraw from.
