# 78. The visual guide, and the rule that made it

2026-09-08 ~10:00 MST. Eight charts in `charts/guide/`, built by
`charts/build_guide.py`, plus `README.md` (the eight rules) and `SOURCES.md`
(77 provenance lines).

## 78.1 The rule

The first chart set (`charts/1..6`) was built in scratchpad scripts that no
longer exist. Three of the six shipped wrong: chart 4 had three points estimated by eye
rather than measured, chart 5's title claimed "same data, same model" while
pairing two different constructions, and chart 6 carried a wrong citation. All
three were caught only because I re-read them afterwards.

So this set has one rule, enforced mechanically:

> **No number is drawn that was not loaded from `results/` or computed from
> `data/` inside `build_guide.py`.** Every plotted value calls `prov()`, which
> prints it with its source and writes it to `SOURCES.md`.

That is not a stylistic preference. It is the only defence against the failure
mode this project's author actually has, which is stating a recalled number as
a checked one. A provenance line cannot be recalled; it either has a source
expression or the chart does not build.

## 78.2 What changed when the numbers were recomputed

Recomputation is not a formality. Four values moved:

```
                              published earlier   recomputed here   why
 1 -> 2 contract ruin ratio        x8.4              x8.18          measured, not read off a chart
 closed trades / gross             135 / -$2.77      141 / -$2.62   3 more sessions of live fills
 fees / net                        $470.92/-$845.42  $478.24/-$848.24  same
 $120/$240 mean P&L                -$2.905           -$2.290        research/58-brackets-resolved.md predated the tranche fix
```

The $120/$240 gap is the notable one: research/58-brackets-resolved.md was written against 1,245
sessions before the explore-tranche leak was closed (research/63-overnight.md). At 998
explore-only sessions the mean is $0.62/trade better. **The conclusion is
unchanged and the number in research/58-brackets-resolved.md is stale.** Anything quoting research/58-brackets-resolved.md's
per-trade means should quote `SOURCES.md` instead.

## 78.3 A disagreement that was not one

Chart 8 initially read "required annualised Sharpe 2.82 at 13,824 trials"
against research/73-dsr-gate.md's **5.65**. That looked like a contradiction and was not:
research/73-dsr-gate.md's table is computed at **250 sessions**, chart 8 at **998**. Running
`dsr_gate.required_sharpe(250, 13_824)` returns **5.67**, reproducing research/73-dsr-gate.md
to within the bisection tolerance.

The chart now plots both curves, which is a better chart than either alone —
it shows the only two levers that exist against trial inflation: more data, or
fewer ideas.

## 78.4 What the charts deliberately do not do

The user asked for "heuristics and generalized patterns to look for, in guru
shape". There are no chart patterns to show. **That is the result, not a gap
in it**, and the guide says so in its first paragraph rather than filling the
space with shapes.

Chart 2 makes the point structurally. The 30/45/60-second points come from
4 sessions of September 2026 book data; the 1-minute-to-4-hour points from 998
explore sessions ending 2024. They are plotted as **two separate series that
are not joined by a line**, because joining them would be exactly the
chart-5 error again — one curve implying one measurement.

## 78.5 The eight

1. The fee is the opponent — 56% of the drawdown, gross CI straddles zero
2. Below ~11 minutes the fee exceeds a tenth of the average move
3. Magnitude is forecastable (R² 0.17), direction is not (AUC 0.50)
4. 1 -> 2 contracts multiplies ruin x8.2
5. The same stop at 1:1 is 2.3x the ruin of 2:1
6. 73% of sign-shuffled versions of the user's own record beat it
7. One good day is not an edge (t +3.41 beside t -0.07)
8. Every test raises the bar (Sharpe 0.8 -> 2.8 at 13,824 trials)

Rules 1, 3, 4, 5 are actionable. Rules 6, 7, 8 are about how to read evidence,
including anything produced by this project.

Reproduce: `.venv/bin/python charts/build_guide.py` (~7s, seeded).

## 78.6 The one hand-typed figure, and one live confirmation

Chart 5's "10 entries at 4.50 / 23.62 / 30.00 points" is read from research/76-forced-symmetry.md,
not recomputed from the order records. It is the single exception to §78.1 and
the footer now says so.

Against that, §78.1's rule paid for itself immediately. `FEES_RT["MNQ"] = 1.22`
had never been checked against money. From the 282 live fills:

```
  fees + commissions      $478.24
  contracts traded            784
  implied round turn      $1.2200   <- exact match to the constant
  average size per fill      2.78
```

**The cost constant underlying every net figure in this project is now
confirmed on live fills to the cent**, and 2.78 lots x $1.22 = $3.39 reconciles
with research/77-your-actual-edge.md's $3.49/RT (which included the 3-lot bracket days). The two
numbers were never in conflict; nobody had done the division.

Charts 4 and 5 carry `bracket_1m.ruin`, which tests the MLL after each trade
closes rather than intrabar. Topstep breaches on unrealised loss (research/68-reconciliation.md), so
both charts state that their bars are floors. At 1 contract behind a $40-$120
stop the gap is small, but it is a gap and it is now on the chart.
