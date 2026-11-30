# 101. What IS constant — and the bias that hid it for 16,000 trials

2026-09-15. Prompted by a question this project had earned:

> "So there's nothing, particularly for the micro nasdaq, that is certifiably
> constant? Ideas of bounce back? Floors and ceilings that won't be touched?
> Is there genuinely nothing or are we poisoned by nonstop losses and flawed
> investigations that poke holes in theory versus acting as irl practice.
> What do these statistics even show? Consistent losses?"

## 101.1 Conceding the bias, because it is real

Every one of 16,230 trials asked the same question: **does X predict the SIGN
of the next move.** That is the hardest question in finance and the one with
the lowest prior of returning anything. It is also not the question a risk
manager asks, and it is not what "floors and ceilings that won't be touched"
means — that is a SECOND-MOMENT question, and volatility is the single most
reliably forecastable quantity in this field.

This project already found that and filed it as a defeat. research/36-volume-decomposed-and-the-news-filter.md: *"volume
predicts SIZE, not SIDE — cleanly."* Recorded as a disappointment. It is an
asset, and nothing was ever built on it. The criticism lands.

So: three non-directional questions, asked properly.

## 101.2 YES — the volatility shape is a certifiable constant

Hour-by-hour sd of 1-minute changes, in ticks, measured separately per year:

```
ET      2021    2022    2023    2024    mean     cv
23:00   7.82   11.18    5.80    8.66    8.36   0.23   <- quietest hour
00:00   8.08   11.03    5.65    8.94    8.42   0.23
19:00   9.37   13.55    6.99   11.55   10.36   0.24
21:00  10.83   14.38    8.26   11.96   11.36   0.19
03:00  15.09   23.50   13.28   17.33   17.30   0.22   <- London open
09:00  31.75   45.74   30.18   37.15   36.21   0.17
10:00  31.47   46.69   31.75   40.98   37.72   0.17   <- loudest hour
15:00  24.03   37.83   23.66   30.31   28.96   0.20
```

**Spearman rho between the 2021 and 2024 hourly profiles: +0.986, p = 7.1e-18.**
Mean coefficient of variation across years: 0.211.

That is the first genuinely stable thing this project has found. The LEVEL
moves with the volatility regime (2022 runs 1.3x the mean, 2023 0.84x) but the
SHAPE — which hours are loud and which are quiet — is essentially invariant.
23:00 ET is the quietest hour of the day and 10:00 ET the loudest, every year,
by a factor of ~4.5.

This is constant, certifiable, and it says nothing whatsoever about direction.
That is exactly the point: **the constants in this instrument live in the
second moment.**

## 101.3 The walls are real, and they are NOT where a random walk puts them

P(price does not touch +/- k*sigma*sqrt(N) within 30 minutes), sigma estimated
from the trailing 60 minutes:

```
   k    random-walk null    OBSERVED    error    wall (ticks)
 1.0             36.5%        41.5%     +5.0            77
 1.5             73.3%        69.3%     -4.0           115
 2.0             90.9%        83.4%     -7.5           154
 2.5             97.5%        90.2%     -7.3           192
 3.0             99.5%        93.7%     -5.8           230
```

**A "2-sigma" wall is breached 16.6% of the time, not 9.1%.** At 3 sigma the
null says 0.5% and reality says 6.3% — more than twelve times as often. Fat
tails and volatility clustering, quantified on this instrument.

This is directly usable and it is the opposite of a negative result: it says a
stop placed by textbook normal-theory is roughly twice as likely to be hit as
the textbook claims. Small excursions are RARER than a random walk (k=1 is
+5.0 the other way) and large ones are much commoner. That shape is stable
enough to plan around.

## 101.4 The practical payoff: measured stop width by hour

One-sided adverse excursion (MAE) for a long, in ticks, explore tranche:

```
            HOLD 10 MIN              HOLD 30 MIN
ET       p50   p80   $risk        p50   p80   $risk
23:00     13    28   $14.00        20    49   $24.50
19:00     16    36   $18.00        29    68   $34.10
21:00     17    39   $19.50        30    68   $34.00
03:00     29    63   $31.50        49   110   $55.00
09:00     56   133   $66.50       124   285  $142.50
10:00     69   144   $72.20       112   248  $124.20
```

(An earlier version of this table took `max` of BOTH excursions and overstated
every number by ~1.7x. Corrected to the adverse side only.)

**At 21:00 ET a 30-minute hold needs ~68 ticks of stop to survive 80% of the
noise.** Break-even is 2.77 ticks. The stop has to be about 25x the break-even
merely to not be hit by noise — which is the arithmetic reason a 4-tick or
8-tick stop is not a risk-management decision. It is a coin flip with a fee.

The 10:00 / 21:00 median-MAE ratio is **3.7x**. Same instrument, same contract,
same rules; only the clock differs.

## 101.5 Bounce-back: real in gross, dead in practice

Forward 30 minutes after a 15-minute move of k sigma. Positive = continued.
First pass, on OVERLAPPING windows, said large moves continue at t=+3.13. That
was the clustering artifact again — every minute starts a new window, so each
move is counted up to 30 times.

Re-run non-overlapping, day-clustered, net of cost:

```
bucket            n     /day   gross     net   t_naive   t_DAY
>= +3 sigma      79      1.0  -1.633  -3.018    -0.57   -0.31
[+2,+3) sigma   970      1.5  +1.544  +0.159    +0.08   +0.80
[-1,+1) sigma 31,239    30.2  -2.284  -3.669    -7.18   -4.32
[-3,-2) sigma 1,021      1.5  +3.373  +1.988    +0.92   +1.47
```

The continuation finding evaporates (+3.13 -> +0.80). But the `[-1,+1)` row is
the largest honest t in the table: **small moves REVERT, t_day = -4.32.**
Trading the fade rather than the follow:

```
gross +$2.236/trade   net +$0.851   t_day_gross +4.12   n=31,239
survives a bid-ask-bounce test: delaying entry 1 bar leaves t=+4.12,
2 bars +4.30, 5 bars +3.51 -- so it is NOT a close-price artifact
```

Then the usual attacks, and it dies:

```
per year   2021 +$0.98   2022 +$4.01   2023 -$1.10   2024 -$0.43   (2/4)
cross-inst MNQ +$0.85 net, MES -$0.36, MYM -$0.70, M2K -$1.41      (1/4 net)
OOS        validate -$1.50/trade (t=-0.07)    vault +$4.42 (n=1,945)
by hour    RTH-only net -$0.118    ASIA-only net -$1.601 (t=-0.43)
cutting N  top-4-per-day: net/trade rises to +$1.20, net/DAY falls to +$4.79
           top-4 high-vol half: +$3.711/trade, +$14.84/day, t=+3.33
           OOS on top-4: validate -$8.32/day
```

Same shape as every event effect in notes/100f: concentrated in 2022, the
high-volatility year, and gone in the larger out-of-sample tranche. **Your
"bounce back" instinct is directionally correct and the effect is genuinely
detectable in gross terms — it is simply smaller than the cost of acting on
it, and it is not stable.**

Note also: the reversion is worth **-$1.601/trade in the Asia hours.** It does
not exist where you trade.

## 101.6 So what do the statistics actually show

Not "consistent losses." Something more specific:

1. **The first moment is close to unpredictable** at every horizon, filter and
   session tested. 16,230 trials. That is established.
2. **The second moment is highly structured and stable** — rho +0.986 across
   four years. Where and when the market is loud is knowable in advance.
3. **The tails are fatter than normal theory** by a factor of ~12 at 3 sigma,
   and that miscalibration is itself stable.
4. **Cost is the only term with a known sign**, and it converts a near-zero
   first moment into a reliably negative one as N grows.

A market that is efficient in direction and structured in risk is the *normal*
finding — it is what the literature would predict, and it is what we got. The
losses are not evidence of a broken method; they are what (2) + (4) produce
when you trade as if (1) were false.

**The usable consequence** is that every constant we found prices RISK, not
direction. You cannot use the volatility shape to know which way to bet. You
can use it to know: which hours are affordable, how wide a stop must be to not
be noise, and that a tight stop in a quiet hour with a wide spread is the worst
available combination — which is precisely the 19:00-22:00 ET, 7-second-hold,
4-tick-stop configuration in research/99-the-50k-session.md.
