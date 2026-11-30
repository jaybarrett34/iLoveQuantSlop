# 54. The roulette question, and the objective that is actually reachable

2026-09-07. Two questions, asked on the same day, with opposite answers.

## 54.1 "The ball is 2% more likely to bounce here" — the arithmetic

The analogy is exact, so it can be checked exactly. A single-number roulette
bet pays 35:1. On a double-zero wheel a number comes up 1/38 = 2.632% of the
time; the bet breaks even at 1/36 = 2.778%.

```
bias needed to break even    US wheel +5.56%    EU wheel +2.78%

a +2% bias  ->  US -3.37%/bet   EU -0.76%/bet    still losing
a +5% bias  ->  US -0.53%/bet   EU +2.16%/bet    EU flips
a +20% bias ->  US +13.7%/bet   EU +16.8%/bet    this is what winners found
```

**A 2% bias is not enough.** It cuts the house edge from 5.26% to 3.37% and
you still go broke, just more slowly. This is not a quibble — it is why the
historical wheel-bias winners (Jagger at Monte Carlo 1873, Hibbs and Walford
at Reno 1947, the Pelayos in the 1990s) are famous. They did not find 2%
edges. They found broken wheels, off by 20-50%.

Now the same table for this project. Express every surviving result as its
gross edge divided by the cost it must beat, then convert to the wheel bias
that would be equivalent:

```
finding                          gross/cost    equivalent wheel bias
MES/M2K spread, beta-neutral        30.3%            +1.68%
OFI fade, 30s                        9.0%            +0.50%
cross-instrument lead-lag        1.3 - 4.0%          +0.22%
FVG, pooled over 24 cells            0.0%             0.00%
retail canon, 620 configs         negative          wheel favours the house
                                                    MORE than a fair one
needed to break even               100.0%            +5.56%
```

**We found the 2% wheel. It is real and it is not enough.** The best result
this project has ever produced is equivalent to a roulette wheel biased
+1.68% when you need +5.56%. That is the whole finding, stated in the units
the question was asked in.

And the gap does not close from the cost side. MNQ's $3.22 round turn is
$1.22 of fees and $2.00 of measured slippage, so perfect passive execution —
zero slippage, which nobody gets — is a 2.64x improvement. Applied to the
best single-instrument edge (9.0%) that reaches 23.8%. Not 100%. Worse, the
one result that got to 30% cannot use that lever at all: the MES/M2K spread
loses to **fees alone**, and no execution skill reduces a fee.

## 54.2 The reframe: "not lose as badly as I typically did"

This is a different objective and it has a different answer. It is also the
first objective in this project that the evidence can actually serve, because
it does not require an edge — it requires knowing there isn't one, which is
the thing we established.

`survival_lab.py`. Real MNQ 60-minute move magnitudes from the explore
tranche at actual traded prices, split by volatility tercile. The SIGN of
every simulated trade is a fair coin, because unpredictable direction is the
established finding (signed OOS R^2 -0.0020 against magnitude's +0.1196), not
a modelling convenience. $<REDACTED> account, $2,000 to the floor, 20 trading
days, 4,000 paths, zero directional edge throughout.

```
        sizing  tr/day  trades  cost paid    median       p05  worst avg   ruin
        flat 1       2      40 $      128 $  24,889 $  23,594 $   24,399   1.0%
        flat 2       2      37 $      120 $  24,754 $  22,762 $   23,920  19.4%
        flat 3       2      33 $      105 $  24,402 $  22,442 $   23,614  38.0%
    vol-scaled       2      39 $      125 $  24,731 $  22,879 $   24,052  11.6%
        flat 1       6     112 $      361 $  24,590 $  22,883 $   23,902  18.9%
        flat 2       6      86 $      278 $  22,993 $  22,574 $   23,420  52.0%
        flat 3       6      69 $      222 $  22,925 $  22,279 $   23,186  66.0%
    vol-scaled       6      95 $      306 $  23,891 $  22,731 $   23,533  43.5%
        flat 1      12     197 $      633 $  24,026 $  22,792 $   23,564  40.6%
        flat 2      12     134 $      431 $  22,941 $  22,500 $   23,191  68.9%
        flat 3      12      99 $      320 $  22,876 $  22,236 $   22,983  80.7%
    vol-scaled      12     146 $      471 $  22,963 $  22,689 $   23,246  66.2%
```

**Ruin runs from 1.0% to 80.7% with no edge anywhere in the table.** Every bit
of that 80x range is choice.

### 54.3 It is not the commissions. It is the barrier.

This corrects something I said earlier in the same session. I claimed that at
zero edge the entire controllable loss is trade count times cost. The
simulation says otherwise and the numbers are not close.

Look at the two extremes. `flat 1 @ 2/day` pays **$128** in cost over the
month and ends at $<REDACTED> — down $111, i.e. the cost and nothing else.
`flat 3 @ 12/day` pays **$320** and ends at $<REDACTED>, down **$2,124**. It paid
2.5x the fees and lost 19x the money.

The reason is that the account dies. It only completes 99 trades of a planned
240 because 80.7% of paths hit the floor first. **The floor is absorbing and
the fees are not.** You do not get bled out by commissions; you get killed by
a $2,000 barrier standing two or three bad trades away, and the fees are a
rounding error next to that.

Which reverses the usual retail advice. "Overtrading costs you in
commissions" is true and almost irrelevant. Overtrading costs you because it
buys more lottery tickets on an absorbing barrier.

### 54.4 The levers, ranked by how much they actually do

```
1. SIZE       1 -> 2 contracts at 2 trades/day:  ruin 1.0% -> 19.4%   (19x)
              2 -> 3 contracts:                  ruin  19% -> 38.0%    (2x)
2. FREQUENCY  2 -> 12 trades/day at 1 contract:  ruin 1.0% -> 40.6%   (41x)
3. VOL-SCALING at IDENTICAL average size:        ruin 19.4% -> 11.6%  (-40%)
```

Size is the most violent single lever and it is the one that feels least
consequential in the moment. Going from one contract to two does not feel
like multiplying your chance of losing the account by nineteen.

### 54.5 H4 passes, for this objective

H4 registered the claim that volatility-scaled sizing raises P(pass) versus
flat size at equal mean edge, requiring >=5pp improvement. Against the
SURVIVAL objective it clears that comfortably: 3/2/1 contracts by volatility
tercile, which averages exactly 2, delivers **11.6% ruin against flat-2's
19.4%** — a 7.8pp absolute and 40% relative reduction, at identical average
exposure and a statistically identical median ($<REDACTED> vs $<REDACTED>).

This is the first positive, actionable, quantified recommendation the project
has produced. It is worth being precise about why it works, because it is not
edge: it is that research/36-volume-decomposed-and-the-news-filter.md found mean P&L flat across volatility terciles
while standard deviation moves ~50%. Sizing down into high volatility gives up
nothing in the mean and removes the fat part of the tail. You are not
predicting anything. You are declining to be maximally exposed on the days
that can end you.

It has NOT been shown for P(pass) on the payout chain, which is what H4
literally registered. That remains open and the registry says so.

### 54.6 The inversion, stated plainly

`bold_vs_timid.py` asked which sizing maximises P(reach +$3,000 before
-$2,000) and found BOLD: at negative edge, best risk was $400/trade at 13.6%
pass, beating $100/trade's 1.4%. That is correct. With no edge, only variance
can carry you to a target the drift never will.

This file asks which sizing minimises damage and finds the exact opposite.

```
maximise P(pass)      ->  BOLD    few big bets, accept the ruin tail
minimise damage       ->  TIMID   1 contract, 2 trades/day, vol-scaled
```

**These are opposite strategies and no sizing satisfies both.** The choice is
not preference or temperament; it follows from which objective you hold. The
one genuine error would be to run bold sizing while holding the survival
objective, which is what "I'll size up to make it back" is.

## 54.7 What this does not cover

The simulation holds for 60 minutes with **no stop**. Real brackets truncate
each trade's loss, which lowers per-trade variance and should therefore lower
ruin further — the direction is clear, the magnitude is not measured here.
A 2:1 OCO loses more often for less each time; at zero edge that is the same
mean with a thinner tail, so the instinct to bracket is right. Quantifying it
is the obvious next run.

Nothing here is an edge. Every number above is what happens when there is
none, which is the case the evidence supports.

## 54.8 The intraday clock — a real shape that earns nothing

Asked directly: is there a generalised intraday trend worth biasing short-term
size or direction on? Two halves, two answers.

### Direction: already tested and dead

research/46-the-cost-artifact.md's table records it. The time-of-day sweep ran 105 cells; **29 cleared
the noise ceiling scored on NET P&L and every one was negative — pure cost
drag — and 0 cleared scored on GROSS.** There is no hour of the day with a
directional bias on MNQ at this timeframe. That sweep is also where the cost
artifact was found, so it is the single most scrutinised negative in the
project.

### Magnitude: the shape is real, stable and large

Median forward move by 30-minute bucket, explore tranche, actual prices:

```
             15-min fwd        60-min fwd     5-min bar range    volume
09:30-10:00   $58  2.09x        $99  1.82x        $73.0          22,872
10:00-10:30   $48  1.71x        $81  1.49x        $60.5          17,664
10:30-11:00   $42  1.48x        $68  1.25x        $51.0          13,623
11:00-11:30   $36  1.27x        $59  1.08x        $45.0          11,038
12:00-12:30   $28  1.02x        $54  0.99x        $37.0           7,887
14:00-14:30   $28  1.00x        $54  1.00x        $35.5           6,868
15:00-15:30   $28  1.02x          — truncated     $33.0           7,900
15:30-16:00   $37  1.31x          — truncated     $40.0          13,400
```

An asymmetric U: a hard morning decay of **2.09x open to midday**, a flat
middle, and a modest **1.31x close ramp**. The 60-minute column cannot show
the close leg at all — a 60-minute forward hold cannot start after 15:00 —
which is why the first pass of this measurement looked like a pure decay. The
shorter hold recovers it.

### But it adds nothing to sizing, and my first answer said otherwise

`survival_lab.py intraday_main()`. Same zero-edge survival simulation, sizing
driven by the clock, by the daily volatility tercile, and by both. Every rule
normalised to the same average contract count.

```
   sizing rule  tr/day  avg size    median    ruin
          flat       2      2.00 $  24,724  18.4%
   vol tercile       2      2.00 $  24,771  11.0%
    clock only       2      2.00 $  24,741  18.1%
   clock x vol       2      2.00 $  24,731  10.6%

          flat       6      2.00 $  23,000  50.0%
   vol tercile       6      2.00 $  23,987  42.4%
    clock only       6      2.00 $  23,144  49.5%
   clock x vol       6      2.00 $  23,956  42.3%
```

**Clock-only is flat (18.1% vs 18.4%). Clock-plus-vol is vol (10.6% vs 11.0%).
The clock contributes nothing once the day's volatility regime is known.**

**The first run of this said the opposite and it was an artifact.** Uncalibrated,
the clock rules came out at 1.82 and 1.88 average contracts against flat's
2.00, and clock x vol showed 8.2% ruin against vol's 11.0%. That entire gap
was the 6% smaller average position. Integer rounding and the [1,4] clip broke
the naive scale factor; solving for the realised mean instead makes the
advantage vanish. **A comparison between rules carrying different exposure is
not a comparison** — the same class of error as scoring significance on net
P&L, and the fourth time in this project a result has evaporated once the
thing being held constant was actually held constant.

### Why the clock is redundant

Because the day-to-day spread is bigger than the within-day spread, and they
overlap:

```
across daily vol terciles   median |60-min move|  $38 / $64 / $100   2.63x
across 30-min buckets                             $52 .. $99         1.92x
```

A high-volatility day is high-volatility at its open too. Conditioning on the
regime already absorbs most of what the clock would have told you.

### The one place the clock may still earn its keep

The simulation hands each path its volatility tercile at the start of the day,
which is optimistic. In reality the day's realised range is not observable at
09:30 — `console.py` already handles this by falling back to prior-day range
until roughly a third of the session exists. So the daily feature is weakest
**exactly where the clock multiplier is largest**, in the first 30-60 minutes.

That is a specific, testable claim and it is NOT tested here: re-run with the
tercile hidden until 10:30 and see whether clock sizing recovers value in the
opening buckets. Until then the honest statement is that the intraday shape is
a reliable fact about risk — the same contract at 09:30 carries about twice
the dollar swing it carries at 14:00 — and not a demonstrated improvement to
any sizing rule.

## 54.9 "Is it just wave and get lucky?"

Not quite, and the two ways it differs both matter.

### What the charting canon actually produced

```
family                             cells  ceiling  passed  best |t_gross|
time-of-day / session structure      105     3.05     0         2.52
classic indicators                    92     3.01     0         2.59
ICT / smart money concepts           216     3.28     0         3.23
volatility / microstructure          207     3.27     0         2.57
total                                620               0
```

Zero of 620, across four independent families. Named corpses: **silver
bullet** (10:00 kill zone) all |t| < 0.7 with the sign flipping on hold;
**squeeze / NR7 / inside bar** the flattest null in the whole sweep, max
|t_gross| 1.67 over 64 cells; **volume gating** changed nothing anywhere.

### But it is not noise, and this is the interesting part

A small continuation tilt shows up independently in two families:

```
classic canon        fading  -$3.09/trade gross    following  +$2.07
volatility family    51 of 56 continuation cells positive gross
```

**The canon is largely taught to fade something that genuinely trends.** The
tilt survives drift removal. It is real. It is +$2.07 to +$2.49 against a
$3.22 toll, so it cannot be collected at retail cost. That is this project's
cleanest answer to "why do popular strategies lose": not because the chart
shows nothing, but because half the advice points the wrong way and the half
that points the right way is smaller than the fee.

### The dividing line that actually holds

```
indicators that measure HOW MUCH   ATR, range, realised vol, Bollinger width
                                   -> the magnitude model, OOS R^2 +0.12,
                                      replicated at 1-second scale (+0.14-0.17)
indicators that claim WHICH WAY    MA cross, RSI, MACD, FVG, ICT, Fibonacci,
                                   order-flow imbalance
                                   -> 0 of 620, signed OOS R^2 -0.0020
```

Same instrument, same bars, in several cases the same design matrix. The
tools that describe volatility work, because volatility is what they measure.
The tools that claim direction do not.

### How much apparent success is pure variance

10,000 simulated traders with **literally zero skill** — coin-flip signs on
real MNQ move magnitudes, 125 trading days, 6 trades/day, 1 contract, $3.22.

```
expected P&L (= -trades x cost)      -$2,415
actual mean                          -$2,458      the fee, and nothing else
fraction PROFITABLE                    24.2%
90th percentile                       +$1,965
99th percentile                       +$5,550
best of 10,000                       +$<REDACTED>     45% on a $25k account
```

**One in four zero-skill traders is profitable after six months.** The best of
ten thousand is up $<REDACTED> and has a six-month track record to prove it. That
is the guru production function; no dishonesty is required anywhere in it.

Now add a $2,000 drawdown floor, i.e. a funded account:

```
survive 6 months                       23.2%
OF SURVIVORS, fraction profitable      74.5%
```

**Three quarters of the survivors look profitable, and none of them has any
skill.** The barrier does the selecting, and the survivors — who are the only
ones you ever hear from — carry what looks exactly like evidence of method.

### So the honest statement

It is not a coin flip. A coin flip breaks even. This is a coin flip minus a
rake, which drifts down at precisely (trades x contracts x $3.22) and has an
absorbing barrier underneath it. "Wave and get lucky" understates the problem
in the mean and overstates it in the variance: luck is not a rare accident
here, it is the 24.2% base rate, and it is common enough to sustain an entire
industry of people who sincerely believe they found something.

**What is not luck is the part you choose.** Same zero edge, same coin:
ruin over 20 days runs 1.0% at one contract twice a day to 80.7% at three
contracts twelve times a day (s54.2). Nothing in this project can tell you
which way the next bar goes. It can tell you, with numbers, which of those two
traders you are being.

### The limit of all of this

Everything above tests MECHANICAL rules on 5-minute bars. Discretionary
reading of a live tape at 20-second resolution is a different object and bars
cannot settle it. The closest mechanisable analogue this project could build
was H5 — order-flow imbalance from a recorded book, which is "watching the
pressure" made numeric — and it came in at 9% of the cost it had to beat
(research/51-h5-decided.md). That is evidence, not proof, and it is the relevant evidence.

## 54.10 What bracket — measured, not asserted

s54.7 said brackets were the obvious next run and left them untested.
`bracket_lab.py`. Real 5-minute MNQ paths, explore tranche, actual traded
prices; each entry walked forward bar by bar checking whether the bar's
high/low touched target or stop; scored both long and short because direction
is a coin. Zero directional edge throughout.

**The comparison holds the SESSION fixed, not the trade count.** A $20 stop
resolves in 2.2 bars and gets ~34 trades a day; a $250 stop takes 26 bars and
gets 3. Comparing per-trade hides the entire effect, because each of those
trades pays $3.22.

```
  stop   targ   R:R  cost drag   win%   mean$  bars  tr/day   ruin(20d, 1 lot)
$   40 $   80   2.0        8%   34.7%  -3.91   5.7      13    15.6%
$   80 $  160   2.0        4%   41.0%  -3.16  12.2       6     8.6%
$  150 $  300   2.0        2%   46.5%  -2.55  17.4       4     7.3%
$  250 $  500   2.0      1.3%      —      —     26       3     6.9%
$  400 $  800   2.0      0.8%      —      —     30       3     8.9%
```

Wider is better until about $250, then it turns. Two mechanisms, both visible:
cost drag falls from 8% of everything risked to 1.3%, and the fee gets paid
4x less often.

### The win-rate trap, quantified

```
stop $40 / target $20  (R:R 0.5)   win rate 62.7%   ruin 98.5%
stop $40 / target $80  (R:R 2.0)   win rate 34.7%   ruin 15.6%
```

**A 62.7% win rate with a 98.5% chance of losing the account.** Win rate is
the most misleading number on the screen; it is the same expectancy
rearranged, and rearranged the wrong way.

But note the ratio matters far less than the width: at an $80 stop, R:R of
2.0 / 1.0 / 0.5 gives 8.6% / 8.2% / 13.0%. At a $40 stop the same three give
15.6% / 45.5% / 98.5%. **Width is first-order; ratio only bites once you are
too tight.**

### What 5-minute bars cannot answer

If one bar spans both target and stop, their order is unknowable at this
resolution. Scoring ties as stop-first versus target-first:

```
stop $20 / target $40    ruin 95.3%  vs   7.5%     UNRESOLVED
stop $40 / target $80    ruin 15.6%  vs  10.9%     partly resolved
stop $80 / target $160   ruin  8.6%  vs   8.9%     resolved
stop $150+               identical to 0.1pp        resolved
```

**Any conclusion about a stop under ~$80 from 5-minute bars is an artifact of
the tie convention, not a finding.** My first run of this reported "tight
brackets are catastrophic, 95.5% ruin" and that headline was largely my own
convention. Answering it properly needs the 1-second depth data, which exists
(56,521 live rows) and is still collecting.

### With the $500 daily loss limit — the version that applies

The first pass omitted the DLL, which is not death but a lockout, and it caps
how wide a stop can be: at $250, TWO losers ends the day.

```
  stop   targ   losses to DLL  tr/day  lockouts/20d   median    ruin
$   40 $   80           12.5      13           0.1  -$1,006   15.8%
$   80 $  160            6.2       6           0.0    -$380    8.4%
$  120 $  240            4.2       4           0.0    -$247    5.3%   <- best
$  150 $  300            3.3       4           0.2    -$214    7.7%
$  250 $  500            2.0       3           0.3    -$176    6.5%
```

**Stop $120 / target $240 minimises ruin at 5.3%.** In MNQ terms that is a
**60-point stop and a 120-point target** (240 and 480 ticks). Median loss keeps
improving past it — $250 stops bleed least at -$176 — so the honest statement
is $120-$250 with 2:1, and the choice inside that band trades a little ruin
against a little bleed.

### And then size, which undoes all of it

```
stop $250 / target $500     1 lot  6.9%    2 lots  36.0%    3 lots  53.5%
```

Same bracket. **Every contract added multiplies ruin faster than any bracket
choice reduces it.** The bracket is worth ~3pp of ruin across its whole
sensible range; the second contract is worth ~29pp. Consistent with s54.4:
size is the violent lever and everything else is trim.

### 54.11 The constraint that overrides all of the above

Account 90000001 holds **$<REDACTED> against a $<REDACTED> floor: $154.58 of room,
or 77 MNQ points at one contract.** The other account (90000002) is at
-$199.14 and already gone.

**Not one bracket in this note is survivable on $155.** The measured optimum
risks $120 of a $155 cushion on a single trade, and the widths that bleed
least risk more than exists. The only brackets that fit are the ones under
$80, which is exactly the region 5-minute bars cannot resolve.

So the bracket question has a good answer and this account cannot use it. That
is an arithmetic fact about room, not a judgement about the strategy, and it
is the binding constraint on anything live.

## 54.12 CORRECTION — the ruin figures above understate, because the model
## only checks the MLL between trades

2026-09-08 ~04:15 CT. `survival_lab.py` tests `if bal <= floor` **after each
trade closes** (lines 110, 278). Topstep does not: `combine_sim.py`'s own
docstring, verified against the rule set, says the MLL "is breached on
INTRADAY net P&L (**realized AND unrealized**)".

So a trade that runs $300 against you and closes flat kills the account in
reality and survives in the model. Every ruin number in §54.2 and §54.8 is
therefore too low.

Quantified on 1-minute paths — same 60-minute unbracketed holds as §54.2, but
carrying each trade's maximum adverse excursion and breaching on it:

```
 lots  tr/day   as published   with intrabar MLL   understated by
    1       2           2.1%              3.0%          +0.9pp
    2       2          21.5%             26.2%          +4.7pp
    1       6          20.0%             22.5%          +2.5pp
    2       6          50.2%             53.8%          +3.6pp
    3       6          62.8%             67.0%          +4.2pp
    1      12          41.3%             43.6%          +2.3pp
```

**Understated by 0.9 to 4.7pp**, uniformly in the same direction. Median MAE
on an unbracketed 60-minute hold is $64 and the 90th percentile is $199 — so
against a $2,000 cushion the effect is real but bounded, and it bites hardest
at larger size, exactly where the cushion is consumed fastest.

**No conclusion in research/54-not-losing.md changes.** The 80x spread across choices, size as
the dominant lever, and the bold/timid inversion all survive; they were about
ratios between rows and the correction moves every row the same way. But the
absolute numbers should be read 1-5pp worse than printed, and the $120/$240
bracket results in research/58-brackets-resolved.md are NOT affected — a bracket caps MAE at the stop
by construction, which is the whole point of having one.

Mean P&L on these trades is **exactly -$3.22**, the cost, to the cent. Zero
edge reappearing for free on a third dataset.
