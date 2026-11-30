# 32. The exit was never measured — and it cost 10x the entry

2026-08-28, first live trade. Found by reconciling the bot's own ledger
against the broker's balance: they disagreed by $34.

## 32.1 The discrepancy

```
bot log      exit 29484.00   pnl +369.28   -> implied balance 25,369.28
broker       exit 29501.00   pnl +335.28   -> actual balance   25,335.28
```

The bot books its exit at `float(cur["c"])` — the close of the last *closed*
5-minute bar. It then sends a market order. Those are not the same moment:
the bar closed at 11:45:00 CT, the fill printed at 11:45:20 CT, and MNQ moved
17 points in those 20 seconds.

## 32.2 Both legs, correctly signed

| leg | reference | actual | slippage |
|---|---|---|---|
| entry | 29671.00 (entry-bar open) | 29669.25 | +7.00 tk ($3.50) |
| **exit** | 29484.00 (bar close) | 29501.00 | **+68.00 tk ($34.00)** |
| **round turn** | | | **+75.00 tk ($37.50)** |

Positive = worse. Note the sign rule, which I got wrong on the first pass:
**the exit trades the opposite direction from the entry, so its multiplier
flips.** Closing a short means buying, so filling *higher* than the reference
is worse. With the entry's multiplier the $34 cost reported as a $34 gain.

## 32.3 Why this is the most important result of the live run

The entire pre-registered decision rule was *"measure entry slippage over ~60
fills; if the mean exceeds 3 ticks the backtest's fill assumption is a
simulation artifact and the strategy stops."*

**That rule watched the wrong leg.** Entry slippage came in at 7 ticks. Exit
slippage came in at 68. The apparatus built to catch exactly this class of
error was measuring one end of the trade and ignoring the other.

And the bias is systematic, not random. The backtest exits at the bar close.
The bot cannot exit at the bar close — it learns the bar has closed only on
its next poll, up to 20s later, and then pays market. **Every exit in the
backtest is at a price the live bot structurally cannot get.** That is the
same class of error as the entry-reference bug in research/26-audit-critical.md C5, in the leg
nobody checked.

Round-turn slippage on this trade was **$37.50 against a backtested edge of
$7.01 per trade** — five times the entire edge. One observation on an
unusually fast tape (a 185-point move) is not a mean, and a quiet bar will
cost far less. But the possibility now on the table is that the strategy's
edge was never real in live terms, and no amount of additional backtesting
could have revealed it.

## 32.4 What changed

- `trade_notes.py` now derives **all prices and P&L from `/api/Trade/search`**,
  never from the bot's log. The log records what the bot *believed*; the
  broker records what happened. The ledger's balance now reconciles to the
  broker to the cent.
- Every trade note reports **both legs and the round-turn total**.
- Cron writes a note every 10 minutes during the session, so this
  accumulates without anyone remembering to look.

## 32.5 What has not changed, and must

The **bot's own governor still books P&L at the stale bar close** in
`close_out`. In live mode `self.balance` is re-read from the broker every
poll, so the DLL and floor checks are safe — they run on broker truth. But
`gov.day_pnl`, which drives the $500 daily-loss halt, is accumulated from the
bot's computed figure. On this trade that figure was $34 optimistic. Thirty
trades of similar error in the same direction would put the DLL check a full
$1,000 out of position.

That is the next fix, and it is a safety fix, not a bookkeeping one.

## 32.6 The decision rule, restated

The old rule is void. The replacement:

> Measure **round-turn** slippage across ~60 fills. If the mean round turn
> exceeds the backtested per-trade edge of $7.01, the edge does not survive
> execution and the strategy stops.

At n=1 the mean is $37.50. That is not yet evidence. It is a warning that the
measurement was pointed the wrong way, which is worse.

---

## 32.7 The census, and how I destroyed most of it

2026-09-01. Five deliberate round turns to grow the slippage sample from 1.
Eight records were written; **five had to be thrown out.**

### The fault was mine, and it is the one I had already designed against

Two `slippage_census.py` processes ran concurrently on the same account.
`pkill -f slippage_census` silently failed — I never checked whether it had
worked — and a second run was started on the assumption that it had. Each
script's `close_position()` then closed whatever the OTHER had open, so
neither run's exit reference described a moment it chose.

This is precisely the failure the bot's desync gate exists to prevent (two
actors, one account). I built that guard, wrote tests for it, and then
walked into the same hole with a script that had no such guard. A separate
window was contaminated by manual orders from the user, which FIFO applied to
the census lot rather than theirs.

### What survived

```
  11:36  buy   round-turn  +$4.50
  11:46  sell  round-turn  +$3.50
  12:09  buy   round-turn  +$1.00
  (five records excluded: overlapping processes and/or manual orders)

  posterior mean   $+3.00
  95% credible     [-$1.34, +$7.34]   Student-t, 2 dof
  P(cost > $7.01)  3.1%
```

Three clean observations. The direction is encouraging — well under the
$7.01 threshold, and far from the $37.50 the first-ever fill suggested, which
now looks like the fast-tape outlier it was always warned to be. But n=3 and
the interval still touches the threshold. It is not a result.

### A statistical correction made along the way

The first posterior treated the sd as KNOWN when it had been estimated from
two points, and duly reported a 95% interval of [$3.02, $4.98] and
"P(cost > edge) = 0.0%". Absurd confidence from two observations. Replaced
with a Student-t treatment (unknown variance), which gave [-$0.86, +$8.85]
and 5.2% — the honest answer. Same over-reading this project keeps having to
catch, this time in the tool built to prevent over-reading.

### Guards added

`harness/singleton.py`, with `tests/test_singleton.py`:

- **PID lockfile.** A money-touching script refuses to start while another
  instance is alive, and says which pid holds it.
- **`kill_and_confirm`.** Never assume a kill worked — poll until the process
  is gone, escalate SIGTERM to SIGKILL, and report honestly. Writing this
  exposed a second bug: a terminated child is a ZOMBIE until reaped and
  `os.kill(pid, 0)` succeeds against a zombie, so the first version reported
  failure on a process that had died.
- **Ownership check per trade.** Before measuring an entry, and again before
  the exit, verify the open position is exactly the one we opened. If it is
  not, abort and record CONTAMINATED rather than measure someone else's
  trade.

### The lesson, which is not a new one

Every guard in this project was written after the failure it prevents. The
desync gate, the wake-gap guard, the orphan sweep, and now the singleton lock
all exist because something broke first. What is worth noting is the
narrowing: this one was caught within minutes, on the data, and cost $0 of
account value — only measurement.
