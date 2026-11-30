# 62. H2 is unreachable as registered — and it took a calendar to see it

2026-09-08 ~03:00 CT. H2 has sat in COLLECTING since research/36-volume-decomposed-and-the-news-filter.md with the blocker
"no economic calendar feed wired yet". Wiring the feed did not unblock it. It
showed the hypothesis cannot reach its own threshold.

## 62.1 The calendar

`harness/calendar.py`, built from primary sources read 2026-09-08:

```
Employment Situation   bls.gov/schedule/news_release/empsit.htm    12 dates
Consumer Price Index   bls.gov/schedule/news_release/cpi.htm       12 dates
Producer Price Index   bls.gov/schedule/news_release/ppi.htm       13 dates
FOMC statements        federalreserve.gov/.../fomccalendars.htm     8 dates
weekly jobless claims  every Thursday 08:30 ET                     53 dates
                                                        98 events, 45 tier-1
```

H2's rule says, deliberately, "a REAL economic calendar not fixed clock
times". That was the right instinct and guessing would have been wrong: BLS
publishes a **"revised news release dates following the 2025 and 2026 lapses
in appropriations"** notice, and 2026 NFP lands on Jan 9, Feb 11, Mar 6,
Apr 3, May 8 — no stable weekday-of-month rule to extrapolate.

## 62.2 The problem

```
tier-1 events in 2026, by whether they fall inside RTH (09:30-16:00 ET)

  CPI    pre-market   12
  NFP    pre-market   12
  PPI    pre-market   13
  FOMC   IN RTH        8
```

**37 of 45 tier-1 releases fire at 08:30 ET — a full hour before the market
opens.** `shadow.py` filters to RTH (`in_rth`, line 75), because the bot only
trades RTH. So the collector can only ever observe **FOMC windows: 8 a year.**

Tagged against the real calendar, the 26 signals collected so far contain
**zero** in a tier-1 window. Not a slow start — a structural zero.

## 62.3 The arithmetic

H2 needs **n >= 60 news-window signals** by its stop date of **2027-01-01**,
which is about four months away. The only reachable events are 8 FOMC
statements a year, of which roughly one falls before the stop. At a generous
one signal per +/-5-minute window, n=60 would take on the order of **seven
years**.

**H2 cannot pass or fail on its own terms. It can only expire.**

## 62.4 What is NOT done about it

The tempting fixes are all the same mistake: widen the window to +/-30 min,
add tier-2 claims, drop the RTH filter, count pre-market signals the bot would
never have taken. Every one of them changes a pre-registered criterion after
seeing that the criterion cannot be met, which is precisely the failure mode
research/47-the-guru-sweep.md s47.5 and the registry docstring exist to prevent. H6's cross-
instrument condition was declined for the same reason on 2026-09-07.

So H2 is recorded as **DECIDED: UNREACHABLE**. Not false — untested, and
untestable by this instrument. The distinction matters: nothing here is
evidence that macro releases do or do not affect signal quality.

## 62.5 If the question is still wanted

It needs a different design, registered fresh with its own trial:

- an **ETH/pre-market collector**, since 37 of 45 releases land at 08:30 ET
  and the entire effect lives outside the session this project trades; or
- a **FOMC-only** hypothesis with an n threshold that 8 events a year can
  actually reach, which means a much smaller n and a correspondingly weaker
  claim.

Both are honest. Neither is H2, and neither gets to inherit H2's registration.

## 62.6 The general lesson

The blocker said "no calendar feed wired yet", which reads like a missing
integration. It was hiding a design fault: **the hypothesis was about events
that occur when the instrument being measured is closed.** That was knowable
on day one from two facts already in the project — releases are at 08:30 ET,
RTH opens at 09:30 — and nobody put them together for a month.

Cheap to check, expensive to leave. Worth doing for every COLLECTING
hypothesis: before waiting on n, verify n is reachable.

## 62.7 The audit this should have triggered — H7 is unreachable too

Applying §62.6 to everything not yet decided, before investing in any more
collectors. Rates measured on explore, against the 183 trading days left to
the 2027-06-01 stop:

```
   id  signals/session   needs   days required   reachable   collecting?
   H7             1.00     500             500          NO   no
  H7b            13.22     500              38         YES   NO  <- gap
   H6             8.86     500              56         YES   yes
   H3                -   2,000               -           -   no data at all
```

**H7 fires exactly once per session by construction** — it is a single 10:30
ET entry in the direction of the opening move. n=500 therefore means 500
sessions, about two years, against 183 trading days remaining. It cannot
reach its threshold. Same class as H2, and just as knowable on day one: a
one-per-session rule and a 500-trade threshold were never compatible.

Recorded **DECIDED: UNREACHABLE**. It already carried a low prior (fails the
research/18-mass-search-results.md trim test, t 1.91 -> 0.91), but that is not why it is closed — it is
closed because it could only ever have expired.

**H7b is reachable and nothing is collecting it.** 13.22 signals per session
needs only 38 trading days. It is the sole REGISTERED hypothesis that could
actually be decided before its stop, and it has no logger. That is the
opposite failure to H7's: a live question with no instrument pointed at it.

**H3 needs two things it does not have** — intraday equities data, and, more
awkwardly, its own decision rule demands "a realistic MEASURED cost, not an
assumed 5bps". Cost cannot be measured without an equities account, which
this project does not have. The data gap is fixable; the measured-cost clause
is not, with the current setup.

Three hypotheses, three different failure modes, none of them about whether
the market does the thing.
