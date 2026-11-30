# 75. The order was rejected, and my pre-flight could not have caught it

2026-09-08 06:35:06 MST. The one-shot did not fire.

```
06:35:05  plan logged, every guard passed
06:35:06  RuntimeError: API error 2:
          "Brackets cannot be used with Position Brackets.
           You must enable Auto OCO Brackets."

account after: $<REDACTED> · 0 positions · 0 working orders
```

Clean rejection. Nothing filled, nothing partial, no orphan, no money moved.

## 75.1 What I did wrong

I added `take_profit_ticks` to `harness/broker.py` at ~23:30 on 09-07, then
pre-flighted it at 03:44 and reported it as thorough. That pre-flight
constructed the request body offline and asserted its correctness:

```
side 0, size 5, stopLossBracket ticks -52 type 4, takeProfitBracket +341 type 1
```

Every one of those assertions was right. **The body was correct and the API
rejected it anyway**, because this account has Topstep's *Position Brackets*
feature enabled, which forbids order-level brackets unless Auto OCO Brackets
is also on.

`--dry-run` returns before placing, by design, so no offline test could ever
have surfaced this. **I validated the request and never validated acceptance.**
Those are different things and I reported the first as if it were the second.

The project has placed `stopLossBracket` orders successfully before
(2026-09-01). Adding the take-profit leg is what crossed the account's
configuration. So the specific failure was introduced by last night's change,
and the conflict it collided with had been latent all along.

## 75.2 Why I did not improvise a replacement

The obvious move at 06:41 was to place a plain market order and let the
account's own Position Brackets protect it. I did not, and the reason is
research/57-the-one-shot.md §57.4: that note spent **0.9pp of P(green)** buying a 7.4-tick margin
against a floor breach, deliberately and with the arithmetic written down.

Placing a 5-lot order whose stop distance I have not read, on $154.58 of room,
would have thrown that away to save a few minutes — and an unknown stop on
this account is the precise failure the whole design existed to prevent. A
rejected order costs nothing. A wrongly-bracketed one can cost the account.

## 75.3 The lesson, which generalises past this order

Every pre-flight in this project tests what it can reach. The tranche guard,
the singleton lock, the sign assertions, the late-fire guard — all offline,
all verifiable, all verified. **The API's acceptance is the one thing that
cannot be tested without spending the thing you are protecting.**

That is not an argument for skipping the offline tests. It is an argument for
saying, out loud, which parts of a system remain untested after they pass —
and I did not. At 03:44 I wrote "everything I touched overnight verified
against the live path", which was false in a way I had no evidence for either
direction.

**Rule: when a change touches an external API, the pre-flight report must
state that acceptance is unverified.** Not doing so converts an unknown into a
claimed known, which is worse than the unknown.

## 75.4 State

Nothing is lost. The account is untouched at $<REDACTED> with $154.58 of room.
The entry window degrades but does not close: 09:35 was 14.63%, 10:00 is
11.5%, 10:30 is 12.2%, and the session runs to 15:08 CT. `open_shot.py --now`
re-derives the plan for the current clock and can fire in one command once
Auto OCO Brackets is enabled in the TopstepX settings.
