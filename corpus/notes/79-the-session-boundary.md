# 79. The session boundary is a third barrier

2026-09-08 ~13:20 CT. The user asked why the OCO target was not "constrained
to the respective interval". It was a correction, and it exposed a real error
in `oco.py` and in what I had told them an hour earlier.

## 79.1 The error

`bounds()` capped the target at `median_range_10d` — a **whole-day** number,
applied identically at 08:35 and at 14:30. It then reported

```
  P(target before your stop) = stop / (stop + target)
```

which is the gambler's-ruin ratio. That formula assumes **unlimited time**.
A trading session is a hard third barrier, and at 13:20 with 102 minutes left
it dominates both of the other two.

I quoted the user "25%" for a 177-point target. That number required a session
that does not exist after about 10:00.

## 79.2 What the interval actually delivers

`interval_table(m, stop, targets)` resolves each bracket against the remainder
of that session only, on 998 real 1-minute explore sessions, both directions
pooled (1,996 paths). Stop 42.3 pts, target 170 pts:

```
       entry   P(target)   P(stop)   P(flat at close)
  08:35 open      14.3%     71.3%        14.3%
       09:30      10.4%     66.4%        23.2%
       11:00       6.6%     60.0%        33.4%
  13:20 (now)      2.3%     43.3%        54.4%
       14:30       0.5%     24.6%        74.9%
```

**Same bracket, same market, 6.2x worse at 13:20 than at the open** — and the
textbook ratio says 19.9% at every one of those rows. The gap between 19.9%
and 2.3% is time the trade does not have.

Note the second column moves too. Late entries are not merely less likely to
win, they are less likely to *resolve*: P(flat at close) climbs from 14% to
75%. A late bracket is mostly a fee plus a coin flip on a truncated path.

## 79.3 What changed in the module

- `interval_table()` added; the plan prints the full target grid with
  `P(target) / P(stop) / P(close)` beside the no-clock ratio, so the two are
  visible side by side rather than one silently standing in for the other.
- `--ratio` became a **floor**, not a target. Pure interval-EV selection
  dragged the bracket to 1.02:1, which maximises expected points and is
  exactly the geometry research/76-forced-symmetry.md measured at 2.3x the ruin of 2:1. EV per trade
  and survival are different objectives and at $155 of room survival wins.
- When the chosen ratio is unreachable in the interval the plan says so
  outright rather than printing a number it cannot support:

```
  !! this interval cannot support 4.0:1 — only 2.6% of real paths
     reach it before the bell
```

## 79.4 The general lesson

Every probability in this project that came from a closed-form ratio rather
than from real paths deserves the same audit. `P = R/(R+T)` is exact for a
driftless walk observed to infinity. Every real constraint — the bell, the
90-day clock, the daily loss limit, a flatten rule — is another absorbing
barrier that the formula silently ignores, and each one moves the answer the
same direction: **down**.

The 5.18% headline P(pass) in research/78-the-visual-guide.md and `oco.py` carries this caveat. It is
an upper bound assuming unlimited time, not an estimate.

Found by the user, not by me. The module had been printing 19.9% next to a
2.3% reality for as long as it existed.
