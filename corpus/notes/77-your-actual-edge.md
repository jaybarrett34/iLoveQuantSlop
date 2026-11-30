# 77. The user's own edge, measured

2026-09-08 ~08:30 MST. The chain research/75-the-rejection.md -> 76 -> here started as a diagnosis
of why the one-shot was rejected and ended somewhere more useful: a direct
measurement of the account's real trading, on real fills, over the 21 days
that produced the entire drawdown.

## 77.1 The gross edge is not measurable

135 closed trades, fees excluded:

```
  mean gross/trade    $-2.77
  sd                  $50.65
  t-statistic         -0.64
  95% CI              -$11.32 to +$5.77       straddles zero

  excluding the 5 bracket stop-outs (the -$364 tail):
  mean                $+2.38   t +0.64        also straddles zero
```

**Not negative — undetectable.** 135 trades against a $50.65 standard
deviation cannot resolve an effect of this size either way. That is the same
detection-floor problem research/48-long-horizon.md quantified for the backtests, now on live
trading: the confidence interval is $17 wide on a $3.49 cost.

Note the trim: removing the five worst trades flips the sign from -$2.77 to
+$2.38 and the t from -0.64 to +0.64. **Five trades out of 135 decide whether
this reads as skill or its absence**, which is exactly why it reads as
neither.

## 77.2 So the P&L is one term

At zero gross edge the account equation has a single surviving variable:

```
  fee per round turn: $3.49

     6.5 RT/day x 21 days  =  $476     <- what was actually done
     4.0 RT/day            =  $293
     2.0 RT/day            =  $147
     1.0 RT/day            =  $ 73
```

Realised drawdown $845.42, of which fees are $470.92. The 6.5 RT/day row is
$476. **Those agree, and the gross contributed nothing distinguishable.**

Trading 2 round turns a day instead of 6.5 would have saved **$329** without
changing a single directional decision, because the directional decisions were
worth zero in aggregate.

## 77.3 Where this sits against the rest of the project

The project reached "expected loss = trade count x cost" from four independent
directions — research/58-brackets-resolved.md's bracket cliff, research/66-trade-management.md's management rules, research/66-trade-management.md
§66.6's frequency synthesis, research/71-instrument-choice.md's contract-count finding. All four were
simulations on historical data.

**This is the same equation, measured on the user's own account, out of
sample, with real money.** It is the only confirmation in the project that did
not come from a backtest.

## 77.4 What was wrong on the way here

Worth keeping attached, because the sequence matters:

- **research/76-forced-symmetry.md §76.5** — I claimed the loss was exit sizing and the disposition
  effect, and recommended not closing manually. Wrong. The manual trading was
  breakeven gross (-$10 over 130 trades).
- The error was computing win/loss ratios **net of a per-trade fee**, which
  shrinks wins and inflates losses. That is research/46-the-cost-artifact.md §46.1, the cost artifact,
  which this project was reorganised around — made on live data, twelve hours
  after I wrote `dsr_gate.py` to prevent the same class of mistake.

Knowing a failure mode by name does not prevent walking into it. The only
thing that caught it was splitting the data a second way and finding the
answer changed.

## 77.5 The recommendation

Ahead of Auto OCO brackets, ahead of anything in seventy-seven notes:

> **Fewer round turns.** Same instincts, same instrument, roughly a third of
> the frequency. It is the only lever measured on this account that has a
> sign.

## 77.6 Chart values verified after publication

The six charts in `charts/` were built at 08:26 for the user. Chart 4's ruin
curve carried three points (3, 5, 8 lots) that I had **estimated by eye rather
than measured**, which is not acceptable in something put in front of someone
as a result. Measured afterwards, 5 seeds each:

```
 lots  measured  chart said    error
    1      3.7%        3.3%    +0.4pp
    2     31.2%       30.3%    +0.9pp
    3     48.5%       45.0%    +3.5pp   <- worst
    5     61.6%       62.0%    -0.4pp
    8     73.5%       74.0%    -0.5pp
```

Close, but the 3-lot point was off by 3.5pp and the headline multiple is
**8.4x, not the 9x I annotated**. Chart regenerated from measured values with
every point labelled.

The lesson is the same one as research/75-the-rejection.md: I put a number in front of someone and
described it as a finding without having run it. It happened to be nearly
right. That is luck, and the next one will not be.

## 77.7 A second chart error, and a worse kind

Auditing the remaining five charts after §77.6 found chart 5 was wrong in a
way that mattered more than a mis-plotted point.

Its title read **"Same data, same model"** and it compared:

```
  magnitude  +0.1458   <- measured TONIGHT on 1-minute data, year-blocked (research/67-vpin.md)
  direction  -0.0020   <- from research/50-working-backwards.md, 5-minute data, different feature set
```

**Those are two different constructions.** The claim in the title was false. The
whole force of the magnitude-vs-direction finding is that it comes from
IDENTICAL design matrices — that is what makes it evidence rather than a
coincidence of two unrelated numbers.

The correct same-construction pair is in research/50-working-backwards.md, 30-minute horizon,
leave-one-year-out with whole-year blocks:

```
                        2021     2022     2023     2024     mean
signed move, M5 spec  -0.0031  -0.0017  -0.0012  -0.0021  -0.0020
|move|, log           +0.1737  +0.1150  +0.0879  +0.1019  +0.1196
```

Chart rebuilt from those, per year, so the reader can see the direction row is
negative in all four years and the magnitude row positive in all four — which
is the actual finding and is stronger than the two-bar version I drew.

**Two of six charts had errors, found only because §77.6 prompted an audit.**
The first was a number I estimated; the second was a title asserting a
methodological property the data did not have. The second is worse: a wrong
number is wrong, but a wrong claim about provenance makes a real finding look
like a fabricated one.

## 77.8 Chart audit completed — 2 of 6 wrong, 6 of 6 now verified

```
chart                          source                          status
1 where the money went         live /api/Trade/search          verified
2 frequency is everything      arithmetic, $3.49 x N x 21      verified
3 your edge                    live fills, 135 closes          verified
4 size lever                   3 points ESTIMATED              CORRECTED §77.6
5 what is predictable          two DIFFERENT constructions     CORRECTED §77.7
6 bracket cliff                research/64-periodicity.md §64.8 explore-only     verified
```

Chart 6's seven points (95.0, 43.1, 18.2, 7.4, 6.1, 3.8, 7.4) all reconcile
against the recorded explore-only table. **But in the 08:52 report I said they
came from "the explore-only bracket table" in research/58-brackets-resolved.md, and they do not —
they are in research/64-periodicity.md §64.8, the tranche-leak correction.** research/58-brackets-resolved.md carries
only a pointer. The values are right; the citation was from memory and wrong.

That is a third instance of the same habit in one morning: stating a thing as
checked when it was recalled. It is the least consequential of the three and
the most revealing, because there was no pressure and no ambiguity — the grep
that would have confirmed it returned nothing and I moved on rather than
noticing it had returned nothing.

**Rule taken from this: a verification command that produces no output has not
verified anything.** Empty output is not confirmation, and treating it as
confirmation is how the other two errors got through.
