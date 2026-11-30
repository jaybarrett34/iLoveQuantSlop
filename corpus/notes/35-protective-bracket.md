# 35. The protective bracket — insurance, not strategy

2026-08-31. Asked for as: *"stop loss and profit limits set for even if I go
offline, my account data should still register the order and won't be lost to
stale numbers. A kind of commit to what we set plan."*

That is a different argument from the one research/33-risk-overlays-and-runway.md rejected, and a better one.
research/33-risk-overlays-and-runway.md asked *does a stop improve the edge* — no, it costs 4–17pp. This asks
*does the position have a defined outcome when the process dies* — and this
week alone the process died three ways: a cron keychain failure, a background
shell teardown, and a scheduled stop before the laptop left the house.

## 35.1 What already exists

Topstep's **$500 daily loss limit is mandatory and server-side**, and their
wording is unambiguous: *"If your Net P&L hits the limit at any point during
the day, your account is liquidated immediately."* Unrealized counts.

So the catastrophic case is already covered — the account cannot bleed out
overnight whether or not our code runs. What it does not give is a *defined*
exit: liquidation at the DLL costs the maximum and the whole session.

## 35.2 Sizing — the width that costs nothing

Adverse excursion over 2,759 explore-tranche trades, 1 MNQ:

```
p50 $66   p75 $129   p90 $217   p95 $304   p99 $633   max $1,349
```

Effect of a protective stop at width W, on real paths:

```
stop W   fires   mean $/trade   vs no stop      t
$  100   34.3%          5.02        -1.99
$  250    7.6%          6.10        -0.91    -0.55
$  400    2.5%          8.62        +1.61    +1.61
```

**At $400 the stop fires on 2.5% of trades and t=+1.61 — indistinguishable
from zero.** So is $250 (t=-0.55). Neither helps nor hurts measurably.

That is exactly the property insurance needs: free while alive, bounding when
dead. research/33-risk-overlays-and-runway.md's "stops cost 4–17pp" stands, but only at tight widths ($100
–250) where the stop amputates the positive skew. $400 sits between p95 and
p99 — too wide to touch the strategy, tight enough to catch a disaster.

**No take-profit.** Capping the upside removes the right tail that carries the
entire edge; research/33-risk-overlays-and-runway.md measured that at -6.9pp. Downside protection only.

## 35.3 Implementation — native bracket, not a second order

ProjectX `Order/place` accepts `stopLossBracket: {ticks, type}` attached to
the entry. Verified against the API reference. Used instead of a separate
stop order because:

- there is no window in which the position exists unprotected;
- there is no second order for us to leak;
- the **broker** holds it, which is the entire point — it survives this
  process dying, the laptop suspending, and the keychain failing.

$400 / $0.50 per MNQ tick = **800 ticks = 200 index points**.

## 35.4 The hazard this creates, and how it is handled

**A bracket that outlives its position is worse than no bracket.** A resting
stop with nothing to close will OPEN a position instead — possibly overnight,
possibly unattended. That is a strictly worse failure than the one being
insured against.

Three defences, all tested:

1. `sweep_orders()` runs after **every** flatten. It queries working orders
   and cancels what it finds.
2. A cancel that **fails halts the bot loudly** rather than being logged and
   shrugged off.
3. Startup reconcile cancels stray orders before trusting any local state —
   the same discipline already applied to stray positions.

Tests in `tests/test_bot_fixes.py::t_protective_bracket`: exit reaps the
bracket, an uncancellable order halts, a clean account stays quiet.

## 35.5 ⚠️ NOT YET VERIFIED LIVE

The dangerous failure is **silent acceptance**: the API takes the order,
ignores `stopLossBracket`, and we believe we have protection we do not have.
A rejected bracket is safe — `place_order` raises and the bot halts before
holding anything. Silent ignore is not.

Only one thing rules that out: place a live bracketed order and check whether
a working stop appears. Until that is done, **treat the bracket as unproven
and do not let it change any other risk decision.** The governor, the DLL and
the flatten all still stand on their own.

Do not mark this note resolved until a live fill has shown a working stop
order at the broker.

---

## 35.6 Live verification result — REJECTED, which is the good outcome

2026-08-31, 12:05 AZ. `verify_bracket.py` run live.

```
placing sell 1 MNQ market with stopLossBracket...
API error 2: Brackets cannot be used with Position Brackets.
             You must enable Auto OCO Brackets.

FINAL: positions=0  working_orders=0   balance $<REDACTED> (unchanged)
```

**Cost: $0.** No position opened, nothing to unwind.

This answers §35.5's question in the best possible way. The failure mode is a
**hard rejection, not silent acceptance** — the exact distinction the test was
run to establish. `place_order` raises, `submit` returns `order_failed`, and
the bot never holds an unprotected position while believing otherwise.

The blocker is an account setting, visible in the user's own screenshot of the
platform: the Order panel and DOM both show **`Position Bracket: Enabled`**.
TopstepX's platform-side bracket and an API-supplied bracket are mutually
exclusive.

### Consequence, handled

With `STOP_USD = 400.0` the bot would now fail **every** entry. So it is set
back to `None`, and the bot trades exactly as it did before. A safety feature
that silently disables trading is worse than the exposure it was addressing.

### To finish this

1. In TopstepX, either disable **Position Bracket** or enable **Auto OCO
   Brackets** (the error names the second explicitly).
2. Set `STOP_USD = 400.0` in `bot.py`.
3. Re-run `python3 verify_bracket.py` and confirm a working stop order
   appears while the position is held.
4. Only then treat §35.5 as resolved.

### What was learned that generalises

The reason to run this live was that a *silently ignored* bracket and a
*working* bracket look identical from the code's side. They still would have,
had the API accepted and dropped it. The rejection was luck of implementation,
not something the design earned — so the verification step stays mandatory
for any future order-path change. This is the same lesson as research/32-exit-slippage-was-never-measured.md: the
only trustworthy source is what the broker actually did.

## 35.7 Setting changed — re-enabled with a fallback

2026-08-31. TopstepX switched from **Position Brackets** to **Auto OCO
Brackets** via the ⚙ beside the Position Bracket dropdown (Order panel and
DOM panel both carry one; the panel-header gear is display options only).

The platform's own explanation of the conflict:

> *Position Brackets automatically aggregate your Take Profit and Stop Loss
> orders at the same price, functioning as a single bracket. **Multiple entry
> and exit orders are not supported on Position Brackets.***

> *Auto OCO Brackets automatically place linked Take Profit and Stop Loss
> orders **per each entry order**.*

That is exactly why an API-supplied bracket was refused: it needs a stop
attached per entry, which Position Brackets cannot express.

No Auto OCO bracket *template* was created. Those are for manual trading; the
DOM now reads `OCO Bracket: Off`, which is correct — nothing platform-side
should attach itself to a bot entry. In particular the take-profit half must
never be applied: research/33-risk-overlays-and-runway.md measured a $250 target at -6.9pp, because it
amputates the right tail the edge lives in.

`STOP_USD` back to `400.0`.

### Fallback added

A bracket rejection now degrades to an **unbracketed entry, logged loudly**,
rather than to no trade at all. Reasoning: Topstep enforces a $500 daily loss
limit server-side no matter what, so an unbracketed entry is exactly last
week's behaviour — while refusing to trade because the *insurance* was
declined would be a self-inflicted outage. It emits `bracket_rejected`, which
notify_watch surfaces.

Tested both ways: bracket accepted, and bracket rejected → still enters, still
logs.

### Still unverified

§35.5 stands until a live fill shows a working stop at the broker. Market is
in the 15:10–17:00 CT maintenance gap. **Run `verify_bracket.py` tomorrow
before the session.**

---

## 35.8 VERIFIED. Four bugs surfaced getting there, all mine.

2026-09-01. §35.5 is now resolved.

```
placing sell 1 MNQ market with stopLossBracket...
  filled @ 29222.00  size=1
  >>> working orders while holding: 1
      id=3474510605 type=4 stopPrice=29422.0 status=1
  >>> BRACKET IS REAL — a stop is resting at the broker
```

Short at 29222.00, stop at 29422.00 — 200 points above = **$400 exactly**,
correct sign, held by the broker. Balance $<REDACTED> → $<REDACTED>.

### The design decision this vindicated

```
  working orders after close: 1
  -> broker did NOT auto-cancel; sweeping
```

**The broker does not clean up the bracket when the position is closed by
other means.** Had `sweep_orders()` not existed — had I assumed brokers reap
their own brackets — a live stop would have been left resting with no
position under it, able to OPEN a fresh short. That was the whole reason for
building the sweep, and it was not paranoia.

### Four bugs, in the order they surfaced

1. **Position Brackets vs API brackets** (§35.6) — an account setting.
   Rejected, cost $0. Not my bug.
2. **Reused custom tag.** `custom_tag` must be unique *per account, forever*.
   Mine was `f"bot-{len(gov.fills)}"` — and `gov.fills` resets every run, so
   run 2's first order reused run 1's tag. Friday burned `bot-0`, which meant
   **every later run's first entry would have been refused.** It never
   surfaced because Monday produced no signal. Now stamped with wall clock
   plus random hex; tested for collisions over 1,000 draws.
3. **Unsigned bracket ticks.** *"Ticks should be less than zero when
   longing."* The offset is relative to the fill, so a long's stop sits below
   and a short's above. The sign now lives in `place_order`, which already
   knows the side.
4. **`WORKING_STATUS` counted cancelled orders as working.** Decoded from
   this run's own orders: 1=Working, 2=Filled, 3=Cancelled, 5=Rejected. My
   set had 3 in it — so `sweep_orders` would have tried to re-cancel an
   already-cancelled stop, failed, and **halted the bot after its first
   exit**. Now inverted to a TERMINAL set {2,3,5}, so an unknown code errs
   toward "still live".

Bugs 2 and 4 were each sufficient on their own to stop the bot trading, and
neither was reachable by any test that did not touch the real API. That is
the point of §35.5 and it is now the standing rule: **an order-path change is
not done until a live fill has proved it.**

### Cost of the whole exercise

$3.78 of profit and about 70 minutes of one session's entry window.

## 35.9 The one that cost the session

`verify_at_open.sh` set `KILL`, ran the verification, then removed `KILL` —
and stopped. **Removing KILL only permits a start; it does not cause one.**
The session agent fires once at 06:20 and never again, so the bot was down
from 06:35 onward and the 06:30–07:45 window was lost after 5 minutes.

Fixed: the script now restarts the bot via `launchctl start` and confirms it
came back. Same class of error as the 2026-08-28 cron failure — a guard
written and scheduled without testing the two together.
