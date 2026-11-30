# 39. Order flow, and a reversal thread that now has three strands

2026-09-01, after the close. Prompted by the user describing, unprompted,
watching "a fight towards a positive end" and being able to tell when the
market "wants to move" — then noting that once the orders fill it goes
"50:50 but room for volatility."

That is Order Flow Imbalance and its resolution, described from the screen.

## 39.1 We can now measure the book

`SubscribeContractMarketDepth` on the ProjectX market hub streams
`GatewayDepth` events. `depth_recorder.py` records them; it is read-only and
imports no order method.

First run produced a **crossed book** — bid above ask, physically impossible.
I had guessed the DomType enum as Bid=1/Ask=2. The docs say:

```
Unknown=0 Ask=1 Bid=2 BestAsk=3 BestBid=4 Trade=5 Reset=6
Low=7 High=8 NewBestBid=9 NewBestAsk=10 Fill=11
```

Inverted. After fixing: 36 snapshots, **0 crossed**, spread a clean
0.50-0.75 points, ~2,200 book events per second. The impossible number is
what exposed the bug — the same pattern as every other real catch here.

Anchor papers: **arXiv:1011.6402** (Cont, Kukanov, Stoikov — *"over short
time intervals, price changes are mainly driven by order flow imbalance"*)
and **arXiv:2112.02947**.

**The catch, stated before any result:** those establish a CONTEMPORANEOUS
relationship. OFI explains the move over the *same* interval, which is close
to tautological — imbalance and move are one event seen twice. Whether OFI
over [t-k, t] predicts [t, t+h] is weaker, contested, and the only version
worth money.

## 39.2 The user's own trades, tested against it

No historical DOM exists, so today's fills were scored against a tick-rule
proxy (Lee-Ready style) computed from 1-second bars: a second closing up is
buy-initiated volume, down is sell-initiated, imbalance = signed sum over the
prior 20 seconds.

**Their entries are uncorrelated with imbalance:** they traded *with* it
20/44 = 45% of the time, 0.6 sd from a coin flip. So they are not reading
OFI, at least not as this proxy measures it.

But the P&L split is not a coin flip:

```
WITH the imbalance     n=19   mean  -$1.43   t=-0.21   win 53%
AGAINST it (fading)    n=24   mean +$14.46   t=+1.85   win 79%
ALL                    n=43   mean  +$7.44   t=+1.37   win 67%
```

**Every dollar came from fading.** Trading with the flow was flat.

## 39.3 Three strands now point at reversal

1. **research/37-the-cross-section-says-no.md** — the momentum rule was significantly NEGATIVE across 20
   stocks, pooled t=-2.51, p≈0.014, and negative even gross of costs. A
   reliably negative momentum rule is a positive reversal rule.
2. **research/36-volume-decomposed-and-the-news-filter.md §36.2** — volume predicted direction only in the 1.5-2.0 band
   and vanished at 2.0-3.0 and >3.0. Not the shape of a real continuation
   mechanism.
3. **This** — the user's profit lives entirely in the fading half.

Three independent cuts, same direction. And the live bot does the opposite:
it follows the bar.

## 39.4 What this is NOT

n=24. t=1.85. **One session.** And I found it by splitting one dataset two
ways and reporting the better half — the exact shape of every overfit in this
project. The correlation across the three strands is suggestive, but strands
1 and 2 come from the same instrument family and 3 is a single afternoon of
one person's discretionary trading.

It is also worth stating plainly that reversal at short horizons is a
*crowded, well-known* effect. If it were freely available at 40-second
horizons on MNQ after $3.22 of round-turn cost, it would not still be there.

> **H5.** On MNQ, a position taken AGAINST the trailing 20-second order-flow
> imbalance has positive expectancy over 30-60 seconds, net of the measured
> $3.22 round-turn cost.
>
> **Test.** Live depth recorded by `depth_recorder.py`, using true OFI from
> the book rather than the tick-rule proxy. Data collected from 2026-09-02
> onward only — today's is the discovery sample and is excluded.
> **Decision:** t > 3.0 AND n >= 500 intervals AND the effect survives the
> zero-edge control (shuffled signs).
> **Stop rule:** if n >= 500 is not reached by 2026-11-01, report underpowered.
>
> Not adopted. The frozen bot rule is unchanged.

## 39.5 Why this matters more than the strategy

`microscalp_lab.py` swept 81 configurations of "fade the 20-second extreme"
on 1-second bars. **Every single one lost money**, with gross edge of $0.29
against a $3.22 cost — a pure coin flip paying transaction costs.

So the mechanical version of what the user does has no edge, while the user
made $328 doing it. Either that is 43 trades of luck, or the discretion —
the part they described as "sometimes it misses out a tiny bit, and I hold a
little" — is carrying it. H5 tests one candidate mechanism for that
discretion. If it fails, the honest answer is that we cannot yet distinguish
their skill from a good afternoon.
