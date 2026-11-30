# 81. Yesterday tells you one thing, and it is not direction

2026-09-08 ~14:30 CT. "Does previous-day history give any connotation or
direction on higher intervals?" Eight tests, pre-specified before running, no
sweep. Explore only (998 RTH sessions <= 2024-12-31); sealed 2026 untouched.
`daily_lab.py`, results in `results/daily_lab.json`.

## 81.1 Direction: nothing, eight ways

```
test                                       n   $/trade      t  shuf p    net$
1. follow yesterday's RTH direction      997     +2.33  +0.22   0.412   -0.89
2. FADE yesterday's RTH direction        997     -2.33  -0.22   0.583   -5.55
3. follow the overnight gap              997     +8.25  +0.77   0.226   +5.03
4. FADE the overnight gap                997     -8.25  -0.77   0.784  -11.47
5. follow 3-day close momentum           994    -11.04  -1.03   0.852  -14.26
6. follow 5-day close momentum           992    +10.19  +0.95   0.176   +6.97
7. long if yesterday closed in top third 772     -0.23  -0.02   0.509   -3.45
8. long after a quiet day                998     -4.98  -0.47   0.681   -8.20
```

Bar was `t > 3.0 AND shuffle p < 0.05`. Nothing came close.

```
  corr(today RTH, yesterday RTH)   -0.0058    R2 0.00003
  corr(today RTH, overnight gap)   -0.0033    R2 0.00001
```

## 81.2 The trap in rows 3 and 6

Two tests show **positive net P&L after costs** — follow the gap at +$5.03 a
trade, 5-day momentum at +$6.97. Neither is real, and the reason is worth
keeping:

```
  follow the gap: $+8.25/trade,  sd $338
  95% CI          -$12.73 to +$29.23
  sessions needed to reach t = 3.0:  15,107  =  60 YEARS
  sessions available:                   998
```

**A daily strategy with an $8 edge and a $338 standard deviation is not
testable on any amount of data a retail trader will ever have.** It is not
that the effect is absent; it is that "profitable" and "unfalsifiable" are the
same reading here. This is research/48-long-horizon.md's detection floor at the daily scale, and
it is the single easiest way to fool yourself with a backtest: run eight
rules, two come back green, quote those two.

## 81.3 Magnitude: strongly yes

The same data answers the unsigned question well.

```
  corr(range_t, yesterday's range)   +0.388
  corr(range_t, 5-day mean range)    +0.523
  corr(range_t, 20-day mean range)   +0.473

  walk-forward OOS R2 for TODAY'S RANGE, n=748
    yesterday alone      +0.071
    5-day mean           +0.231   <- best
    1 + 5 + 20 day       +0.223
```

**OOS R2 0.231 at the daily scale**, against 0.14-0.17 intraday (research/51-h5-decided.md
s51.7) and ~0.000 for signed return anywhere. The simple 5-day mean beats both
yesterday alone and the three-feature blend, which is what an honest R2 of this
size usually looks like.

## 81.4 Acted on

`oco.py` capped its target with `median_range_10d` — an arbitrary choice. It
now uses the **5-day mean range**, which is the empirically best predictor
here. That is the whole practical yield of this note: yesterday cannot tell
you which way, but it sets how wide, and how wide is the parameter the OCO
actually needs.

Eight trials added. Project count 13,838 (research/73-dsr-gate.md, research/80-the-tick-scale-surge.md).
