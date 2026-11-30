# 87. Bracket geometry is trade frequency in disguise

2026-09-08 ~21:40 CT, working unattended. Two findings that correct things I
told the user earlier today, both traceable to the same confusion.

## 87.1 Expected P&L per trade does not depend on the bracket at all

At zero directional edge, with barriers S (stop) and T (target), the
first-touch probability is `P = S/(S+T)`, so

```
  E[gross] = P·T − (1−P)·S = ST/(S+T) − TS/(S+T) = 0     for EVERY S, T
  E[net]   = −fee                                        for EVERY S, T
```

**Bracket geometry cannot change expected P&L per trade.** I had been saying
wider brackets "amortise the fee", which implies better per-trade economics.
They do not. The 18 live `auto_run` trades agree: mean $+1.53, 95% CI
−$5.50..+$8.56, which contains the predicted −$1.22 and rejects nothing.

What geometry actually controls is **how long a trade takes to resolve**, and
therefore how many trades per hour, and therefore fee burn per hour. Measured
holds from live fills:

```
  stop/targ   trades/hr   fee $/hr   hours $140 of room survives
    8/16           95.0    $115.90         1.2h
   10/20          122.4    $149.33         0.9h
   20/40           74.1     $90.40         1.5h
   20/60           16.0     $19.52         7.2h
   40/80           14.5     $17.69         7.9h
```

**8.5x the burn rate for identical expected P&L per trade.** "Trade less" and
"use wider brackets" are not two levers. They are one lever seen from two
angles, and the units that matter are dollars per hour, not dollars per trade.

## 87.2 Chart 5 was measuring frequency, and its conclusion reverses

`charts/guide/5_the_bracket_you_had.png` says "the same stop at 1:1 is 2.3x
the ruin of 2:1". `bracket_1m.ruin` derives trades-per-day as
`390 / mean_hold`, so a wider target silently buys fewer trades per day. Hold
that constant:

```
$40 stop fixed, 1 contract, 20 days, $2,000 MLL

  ratio   mean hold   native tpd   ruin @ native   ruin @ tpd=6   ruin @ tpd=20
  1.0:1       15.3m           25           42.2%           0.0%           25.1%
  1.5:1       21.8m           17           24.2%           0.2%           34.7%
  2.0:1       27.4m           14           18.2%           0.7%           39.1%
  3.0:1       36.2m           10           10.5%           1.7%           41.2%
```

**At a fixed trade count the ordering inverts.** At 20/day, 3:1 carries 41.2%
ruin against 1:1's 25.1%. The mechanism is plain once seen: a 3:1 wins 25% of
the time, so its losing streaks are far longer, and a fixed floor is breached
by streaks.

So the chart's *number* is right for the trader it describes — someone who
enters, waits for resolution, and re-enters — because that trader's frequency
falls automatically when the target widens. Its *explanation* was wrong, and
the wrong explanation gives dangerous advice: **anyone who adopts 3:1 while
keeping their trade count constant makes their ruin worse, not better.**

The user's account is exactly that case. research/76-forced-symmetry.md found all ten entries forced
to 1:1 and I framed the fix as "get to 2:1". The real fix was always the trade
count; the ratio was a proxy for it.

## 87.3 What this changes

- Chart 5 needs its subtitle rewritten to name frequency as the mechanism, and
  a second panel at fixed trades-per-day showing the reversal.
- `oco.py`'s `--ratio` floor is still defensible, because a real trader's
  frequency does fall with wider targets — but the module should say why.
- The one honest headline stays what it has been since research/77-your-actual-edge.md: **the number
  of round turns is the only term in the equation that is not zero.** Every
  other finding in this project has turned out to be that fact in a costume.

## 87.4 How this was found

Not by an audit checklist. By deriving `E[gross] = 0` for all (S,T) while
designing an experiment, noticing it contradicted what I had been telling the
user for six hours, and then asking what `bracket_1m.ruin` was actually
varying. **The arithmetic was available on day one and nobody did it** — the
same shape as research/78-the-visual-guide.md s78.6, where the cost constant went unverified against
money for the life of the project until somebody divided.

---

## 87.5 Confirmed live, same evening

`auto_run.py` was reconfigured to two wide cells (32/64 and 48/96) at 21:45 CT
specifically to test s87.1. Measured on live fills:

```
    cell    n   med hold   +gap   trades/hr   fee $/hr   hours $104 of room survives
   tight   11        24s    46s        77.6     $94.66        1.1h
   wide     3       370s   384s         9.4     $11.45        9.1h

  measured burn-rate ratio   8.3x
  predicted from explore holds  8.5x
```

**8.3x against a predicted 8.5x.** The prediction came from historical hold
lengths and the confirmation from tonight's live fills, hours apart, and they
agree to within 2%.

Per-trade means are tight $-1.77 (n=11) and wide $-1.05 (n=3), both consistent
with the predicted $-1.22 to $-1.52 and both far too small a sample to
distinguish from each other — which is exactly what s87.1 says should happen.
The geometry moved the burn rate 8x and left the per-trade expectation alone.

**This is the first prediction in the project that was derived from arithmetic,
registered before the data existed, and then confirmed on live money.**
