# 80. Tick-scale surge, 10 up / 5 down — tested and dead

2026-09-08 ~14:00 CT. User request: intrasecond swings at 30-50 contracts,
+10 ticks target, hard 5-tick stop, "capturing surges". Built `surge_lab.py`,
ran it on 78,290 live book rows across 5 clean segments. Six entry rules.

## 80.1 Two blockers before any data

**Position limit.** research/14-static-25k-recalibration.md: 2 minis / 20 micros on the $25K Static. 30-50
contracts is not permitted on this account at all.

**The fee converts the ratio.** The bracket is 2:1 in ticks. It is not 2:1 in
money, because the fee is per contract and does not scale with the edge:

```
 lots  stop 5tk  targ 10tk  fee RT   NET win  NET loss  breakeven p
   20       -50        100   24.40    +75.60    -74.40       49.6%
   30       -75        150   36.60   +113.40   -111.60       49.6%
   50      -125        250   61.00   +189.00   -186.00       49.6%
```

**A 2:1 gross bracket is a 1:1 net bracket at every size.** Break-even needs
P(target) = 49.6%; the barrier geometry gives 33.3%. The signal must supply
16.3 percentage points before the first dollar.

## 80.2 The result

```
SCORING = MID (ignores the spread)          n     P(tgt)   mean tk   net/lot
  null (coin)                           5,101     36.8%     +0.52      -0.96
  OFI surge FOLLOW                        534     33.9%     +0.08      -1.18
  OFI surge FADE                          534     41.8%     +1.26      -0.59
  price surge >=2tk FOLLOW              3,819     37.1%     +0.57      -0.94
  price surge >=2tk FADE                3,819     39.0%     +0.84      -0.80
  book imbalance >0.5 FOLLOW            1,223     41.9%     +1.28      -0.58

SCORING = BOOK (long buys ASK, sells BID — what fills)
  null (coin)                           5,101     28.2%     -0.76      -1.60
  OFI surge FADE                          534     34.1%     +0.11      -1.16
  book imbalance >0.5 FOLLOW            1,223     32.8%     -0.08      -1.26
```

**Every rule loses money at every size.** The best realistic hit rate is 32.8%
against a 49.6% requirement.

## 80.3 The two numbers that explain it

**The market is fair in ticks.** The null on MID returns +0.52 ticks, which is
exactly the barrier asymmetry: `0.368 x 10 - 0.632 x 5 = +0.52`. No edge, no
anti-edge. A coin.

**The drag is the whole story.** In ticks:

```
  fee    $1.22 / $0.50 =  2.44 ticks per contract round turn
  spread                  ~1.30 ticks  (MID null 36.8% -> BOOK null 28.2%)
                          ----
  total                   ~3.74 ticks
```

The trade's entire range is 15 ticks, from -5 to +10. **The drag is a quarter
of the range before direction is considered.** Crossing the spread alone costs
8.6 percentage points of hit rate — more than any signal tested gained.

This is research/51-h5-decided.md s51.5's cost-to-move ratio one more order of magnitude down:
36% of the average move at 30 seconds, and now 25% of the entire bracket at
tick scale. The direction of that trend has been consistent across every
horizon this project has measured.

## 80.4 What would have to be true

A signal lifting realistic P(target) from 28.2% to 49.6% — **21.4 points**.
The best thing found in 13,824 prior trials moved a hit rate by roughly 5.
Registered as FAIL. Six trials added; the project count is now 13,830 and the
DSR bar rises accordingly (research/73-dsr-gate.md).

Reproduce: `.venv/bin/python surge_lab.py`.
