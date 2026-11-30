# 55. Three silent failures in the collection layer

2026-09-07, evening. None of these threw an error. All three would have gone
on reporting success while producing nothing, which is the failure mode this
project keeps rediscovering: **an absence that resembles data.**

## 55.1 The notifier had been dead for three days

`com.topstep.notify` and `com.topstep.journal` exited 1 on every tick since
2026-09-04 and nobody was told, because the thing that tells you was the thing
that died.

Cause: both plists ran `/usr/bin/python3`, which is **3.9.6**. ProjectX
returned `2026-09-04T07:27:56.58603+00:00` -- five fractional digits.
`datetime.fromisoformat` accepts only 3 or 6 before Python 3.11 and raises
`ValueError` otherwise. Five other agents ran on the same interpreter.

Fixed in two places, because either alone is fragile: `_dt` now pads the
fractional field to six digits (verified against 3.9.6 and 3.14.6, and against
0/1/3/5/6-digit inputs), and all five plists were repointed at the venv.

## 55.2 Reviving it spammed the phone

The revived notifier immediately sent **one text per unseen trade for three
days of manual trading**. The existing guard was:

```python
priming = not st          # silences a FIRST run only
```

State existed, so this was not a first run, so it replayed everything.

**A notifier that has been dead has no business replaying history** -- the
information is stale and the volume is the harm. Two guards, both tested:

```
STALE_HOURS = 4    state older than this re-primes instead of replaying
MAX_SEND    = 4    hard cap per tick, whatever the cause
```

Messages are sorted ALERT-first so that when the cap bites it drops routine
fills rather than the reason you would want to be woken. Verified: stale state
with 270 pending sent **0**; fresh state with 268 pending sent **4**, the last
reading "...and 264 more events this tick".

The cap matters more than the staleness rule. The staleness rule fixes this
cause; the cap bounds the next one.

## 55.3 Every contract id expires in three days

`fvg_shadow`, `depth_recorder`, `shadow` and `console` all hardcoded
`CON.F.US.<ROOT>.U26`. **September 2026 futures roll 2026-09-10 and expire
2026-09-18.** A stale contract id does not error -- it returns HTTP 200 and an
empty or frozen bar list. Every collector would have kept running, kept
printing "0 new", and kept looking healthy.

This is exactly research/51-h5-decided.md s51.1 again, one layer up: the frozen order book was
a dead feed that looked like a book; a rolled contract is a dead symbol that
looks like a symbol.

`harness/contracts.py` resolves the front month from the broker, which already
answers the question -- `/api/Contract/search` returns exactly one contract per
root with `activeContract: True`, so no roll calendar or expiry arithmetic is
needed. Cached 12 hours, logs `ROLLED old -> new` on change, and falls back to
a stale cache **loudly** on API failure, because a silent fallback would
recreate the bug it exists to prevent.

Wired into `fvg_shadow.py` and `depth_recorder.py`; both smoke-tested live
against the overnight session.

Found with three days to spare. That is luck, not process.

## 55.4 H6 is viable, and the arithmetic was worth checking

The FVG shadow log held 3 records, all `eligible: False` (`bar_index` 18, 35,
37 against `MAX_ENTRY_BAR = 16`). That looked like a dead collector. It is not
-- the agent deployed today, **after** the Labor Day 13:00 ET close, and
picked up three late-session gaps.

Measured on 1,032 explore sessions, gap >= $10, entry bar <= 16:

```
                          eligible/session   days to n=500
MNQ only                        2.22              226      MISSES the deadline
all four instruments            8.86               56      mid-November 2026
H6 stop date 2027-06-01 = ~185 trading days; needed rate 2.70/day
```

**MNQ alone would not have made it.** The four-instrument extension is what
makes H6 completable, and all four contracts were verified returning bars.
14% of sessions produce zero eligible signals, which is expected, not a fault.

## 55.5 State of collection

All seven agents at exit 0, all on the venv interpreter:

```
com.topstep.depth       09:25 ET Mon-Fri, 400 min, stale-book watchdog + resolver
com.topstep.fvgshadow   every 300s, four instruments, resolver      -> H6
com.topstep.shadow      every 300s                                  -> H2
com.topstep.notify      every 120s, staleness re-prime + burst cap
com.topstep.journal     every 600s
com.topstep.report      13:15 AZ
com.topstep.crypto      collector                                   -> H1
```

Nothing in this note is a result. It is the difference between the next two
months producing data and producing the appearance of data.

## 55.6 The same repeat-spam bug, in my own watcher, 10 hours later

2026-09-08 09:12 MST. `live_watch.py` emitted "WARNING bracket legs dropped to
0" on **every 45-second poll** while an unbracketed position was open. The
condition persists by nature, so a real alert became a flood — three
notifications in ninety seconds, each carrying no new information.

This is §55.2 exactly: the notifier that replayed three days of trades because
it announced a STATE rather than a CHANGE. I wrote the fix for that at 23:40
and then shipped the identical bug in a file I created twenty minutes later.

Fixed the same way: emit on CHANGE, then stay quiet, then re-announce every 20
minutes while the condition persists. Also corrected two things the incident
exposed:

- the EMERGENCY line hardcoded "a 5-lot position" — it was written for the
  one-shot and fired on a 1-lot position the user opened manually.
- the barrier-distance math assumed LONG. On the user's short it reported the
  floor in the wrong direction, which I published before catching it.

**Three separate defects in one alerting path, all of the form "written for
the expected case, fired on the actual one."** The watcher was built at 23:00
for a 5-lot long placed by me at 09:35; what it met was a 1-lot short placed
by the user at 11:09.
