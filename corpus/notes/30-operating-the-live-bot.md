# 30. Operating the live bot: reading state, and touching it by hand

Written 2026-08-28, mid-session, in answer to: *can I check my holdings
periodically without modifying state, and what about viewing from the app /
running manually?*

## 30.1 Read-only checking — yes

`status.py` exists for this. It touches exactly three endpoints, all of them
searches:

| endpoint | what it gives |
|---|---|
| `POST /api/Account/search` | balance, `canTrade` |
| `POST /api/Position/searchOpen` | open positions |
| `POST /api/Order/search` | recent orders (`--orders`) |

There is no code path in it that can change state: `place_order`,
`cancel_order` and `close_position` are never imported. That is a structural
guarantee, not a promise about my carefulness — the mutating methods are not
in the module's namespace, so a typo cannot reach them.

Cost is ~3 requests per run against a 200-req/60s budget that the bot is
using at 3/min. Running it once a minute all session would still be
comfortably inside the limit.

```
python3 status.py            # balance, P&L, room to floor, positions, bot pid
python3 status.py --orders   # + orders in the last 24h
```

## 30.2 Viewing in the TopstepX app — safe. Trading in it — not.

Viewing is just another reader; it cannot collide with anything.

**Placing or closing a trade by hand while the bot runs is a different
matter, and it is genuinely unsafe.** `bot.py` calls `reconcile` exactly
once, at startup (`bot.py:673`). After that `self.position` is a *local
cache*. Nothing re-read it. And the governor's DLL and floor arithmetic —
the machinery whose entire job is to keep the account inside Topstep's
rules — is computed **from that cache**. So:

- Close a position by hand → the bot still believes it holds one. It keeps
  marking a phantom position to market. Every risk number it computes from
  that point is fiction, including the one guarding the $<REDACTED> floor.
- Open a position by hand → the bot's equity math ignores your exposure
  entirely, and its 15:05 CT flatten calls `close_position` on the
  contract, which will close *your* trade too.

The second is survivable. The first is how an account fails a rule the
governor was written to make unfailable.

### The fix: a desync gate

Added today. Every step, before anything else, the bot compares the broker's
open-position **count** to its own cache, and halts on any mismatch:

```
if n and self.position == 0:   halt "broker shows N open, bot believes flat"
if n == 0 and self.position != 0: halt "bot believes it holds, broker flat"
```

Counts only. `type` is an undocumented enum — `submit` already refuses to
infer direction from it (research/26-audit-critical.md), and this must not either.

It **halts rather than auto-corrects**. A mismatch means something outside
this process is acting on the account; guessing which side is right is how
you send an order into a position you do not understand.

**Be clear about what a halt does and does not do.** It stops the bot. It
does *not* touch a position it did not open. So if you open a trade in the
app, the bot halts and your position stays open, live against the DLL and
the $<REDACTED> floor, with nothing watching it — the halt hands it back to you,
it does not resolve it. And when you next start the bot, startup reconcile
flattens whatever it finds, so **restarting will close your manual trade.**

That is what makes `touch KILL` before trading by hand a rule rather than
advice: the desync gate protects the bot's arithmetic from you, not your
position from the bot.

One more subtlety: the gate requires **two consecutive** mismatched polls.
`close_out` sets `self.position = 0` and fires the close in the same breath
— unlike `submit`, it never waits for the broker to confirm flat — so a
still-settling exit reads as a mismatch for one poll. One transient tick must
not halt a healthy bot; a real desync persists and is caught 20s later.

Three tests in `tests/test_bot_fixes.py` cover it: broker-holds/bot-flat,
bot-holds/broker-flat, and the negative case that agreement stays quiet.
Adding the gate immediately exposed five *test fixtures* that hand-set
`bot.position` without giving the fake client a matching position — i.e. the
fixtures were themselves desynced. They are fixed.

**The rule, plainly: watch in the app all you like; if you want to trade by
hand, `touch KILL` first and let the bot stop.**

## 30.3 Running manually

```
touch KILL                     # stop the running bot (it flattens, then halts)
rm KILL                        # ...and allow starting again

./run_session.sh &             # same path cron uses; safe to invoke by hand
                               # (it refuses to start a second bot, respects
                               #  KILL, and waits for the RTH open)

python3 bot.py --username <TSX_USER> --account 90000001 --poll 20
                               # dry run — no --live, places nothing
```

Always `-u`. `run_session.sh` now passes it. Without it stdout sits in a 4 KB
buffer and a perfectly healthy bot's log looks dead for hours, which is
exactly how one got mistakenly killed on 2026-08-27.

## 30.4 Two logging bugs this exposed

**Stale halts.** `status.py` first reported `HALTED: signal` while the bot
was healthy. Runs append to one shared `results/bot_log.jsonl`, and a dying
process writes its halt *after* its replacement has already logged its start
— so "records after the last start" still picked up the dead run's halt.
Scoping by file order cannot work. Every record now carries `pid`, and
`status.py` filters on the live one, falling back to today's records **and
saying so** when there are no pid stamps rather than quietly guessing.

**Never edit a shell script while it is executing.** Rewriting
`run_session.sh` in place while bash was mid-script shifted the file under
the interpreter's saved byte offset; it resumed mid-word and ran garbage
(`line 74: aken: command not found`), which re-executed the launch line and
started a second bot. No harm done — the account was flat — but on a day
with an open position that is two bots on one account, which is the failure
mode `run_session.sh`'s own already-running check exists to prevent. Stop
the script, then edit.
