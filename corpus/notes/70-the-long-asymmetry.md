# 70. Chasing down the 1.6pp — where the long advantage actually lives

2026-09-08 ~03:00 CT. research/57-the-one-shot.md §57.9 recorded a 1.60pp advantage to LONG on
the armed order (14.63% vs 13.03%) and explicitly declined to explain it:
"an unexplained empirical asymmetry rather than dressed up". This is the
attempt to explain it.

## 70.1 It is entirely in survival, not in reach

```
  side  survives stop  of those, reach   product
  LONG        15.43%           94.8%    14.63%
 SHORT        13.23%           98.5%    13.03%
```

P(green) factors cleanly. Longs survive the 13-point stop **2.2pp more often**
and, once surviving, reach the target slightly LESS often (94.8% vs 98.5%).
The survival term is the whole story and it more than offsets the reach term.

## 70.2 A diagnostic that looked contradictory and was not

A symmetric barrier test at the stop distance says the market moves **13 points
DOWN first 52.00% of the time** and up first 48.00%. That should hurt longs,
and it appears to contradict §70.1.

It does not, because the two tests measure different events. The symmetric
test resolves on the first 13-point move in **either** direction, which is
dominated by noise around the entry. The real long is killed only by a 13-point
**drawdown from entry** and is completely unaffected by a 13-point rise. Being
first to move 13 points and being first to draw down 13 points are different
questions, and only the second one is the trade.

At the target distance the process is essentially symmetric: 50.06% down first
vs 49.94% up. So there is no directional bias in the market at the scale of
the target — the asymmetry is entirely a property of the PATH.

## 70.3 The mechanism, and it is not the folk version

The obvious story is "indices go up by escalator and down by elevator", which
predicts up-journeys have shallower counter-moves. Measured on journeys that
actually reach +/-85.25 points:

```
               journey     n   median     mean      p75   >13pts
  UP to +85 (drawdown)   449     24.8     29.5     45.2    67.0%
   DOWN to -85 (rally)   450     23.9     29.7     42.9    70.4%
```

**The medians are the same** — 24.8 vs 23.9, and the down-journey median is
marginally SMALLER. The mean, the p75, the whole centre of the distribution:
no meaningful asymmetry. The folk story is not what is happening.

The entire effect is in the **left tail**:

```
counter-move stays under 13 points:  up-journeys 33.0%   down-journeys 29.6%
```

**Slightly more up-journeys begin without any pullback deeper than 13 points.**
That 33.0/29.6 ratio is 1.115; the survival ratio it has to explain is
15.43/13.23 = 1.166. So this accounts for most but not all of the 1.6pp.

## 70.4 What to conclude

The long advantage is real, small, and lives in the shallow-pullback tail of
upward journeys rather than in any directional drift or any difference in how
violently the two directions move. It is **not** the equity risk premium —
research/57-the-one-shot.md §57.9 already ruled that out on horizon grounds — and it is **not**
the escalator/elevator asymmetry either, which the medians here refute
directly.

It is worth 1.6pp, one of four years goes against it, and the mechanism is a
tail property that could plausibly be sample-specific. **Nothing about this
upgrades the trade.** It converts an unexplained number into a weakly
explained one, which is a smaller improvement than it sounds and is recorded
as such.

Trials: 6 diagnostics. Ledger ~13,760.

## 70.5 Bold vs divided play, tested rather than cited

research/57-the-one-shot.md §57.3 invoked Dubins & Savage — bold play maximises P(reaching a goal)
in a subfair game — and then reasoned that every configuration tested WAS bold
play, so the size question reduced to cost. That left the actual claim
untested: is one full-cushion shot better than several smaller sequential
ones? Tested at the live geometry, 5 lots, entry 09:35, second and third
attempts starting the bar after the previous stop:

```
                              plan  stop tk  targ tk  P(green)
              1 shot, full cushion       59      340    15.53%
        2 shots, half cushion each       28      343    14.93%
       3 shots, third cushion each       18      345    13.93%
```

**Monotone in division: -0.60pp for splitting in two, -1.60pp for three.**
Bold play is optimal here, empirically, not just by citation. The mechanism is
visible in the stop column — dividing the cushion narrows each attempt's stop
to 28 or 18 ticks, and research/58-brackets-resolved.md established that tight stops are a cliff.
Extra attempts do not compensate for each one being far more fragile.

### A number worth being explicit about

The full-cushion shot at **59 ticks reads 15.53%**, where the ARMED order at 52
ticks reads 14.63%. That 0.9pp is the price of the slippage buffer, and it was
paid deliberately: 59 ticks consumes the entire $154.58, so any slippage at
all on the stop fill breaches $<REDACTED> rather than landing above it. research/57-the-one-shot.md
§57.4 chose 52 for a 7.4-tick margin against a 4-tick measured slippage.

So the armed order is **not** the P(green)-maximising configuration. It is the
P(green)-maximising configuration subject to not converting a stop-out into a
hard MLL breach. That trade was made explicitly and is worth restating rather
than leaving buried.

Trials: 3 division plans. Ledger ~13,763.
