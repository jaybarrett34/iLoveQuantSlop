# 74. The overnight run — index and what actually changed

2026-09-08 06:10 CT. Written before the one-shot fires so the record exists
independent of its outcome. Seventeen notes overnight (58-73). This is the
map.

## 74.1 Things that were WRONG and are now fixed

```
research/46-the-cost-artifact.md s46.7   every explore dollar figure was 13.5% high — the price
                 series was ratio back-adjusted and the loader defaulted to it
research/54-not-losing.md s54.12  ruin figures understated 1-5pp — the MLL was checked between
                 trades, but Topstep breaches on intraday UNREALISED P&L
research/59-what-an-attempt-is-worth.md-60      the SAME error, found by grepping for the pattern after 54.12
research/60-the-option.md s60.4   payout terms wrong in both directions: split 50%->90%,
                 cap $4,000->$2,000/$3,000
research/64-periodicity.md s64.8   bracket_1m read raw JSON, bypassing the tranche guard —
                 research/58-brackets-resolved.md-63 all included spent 2025 data
research/55-collection-integrity.md         notify + journal dead 3 days (Python 3.9 fractional seconds);
                 every contract id expiring in 3 days
```

Six real errors. Four were found only because a number looked impossible and
got attacked rather than published.

## 74.2 Things that were CLOSED

```
H2   UNREACHABLE  37 of 45 macro releases fire before the market opens
H7   UNREACHABLE  a one-per-session rule cannot reach n=500 before its stop
H4   FAIL         vol-scaling helps survival, does nothing for P(pass)
periodicity       Heston lag-1 does not replicate (t -0.97)
quarter-hour      mechanism real (1.22x volume), return 7.9% of the fee
attention/BHOS    +$96/trade candidate, killed four ways
overnight/ETH     cost 2.9x more binding — recorded as a boundary, not swept
```

## 74.3 Things that SURVIVED, and are now better measured

```
$120/$240 bracket   3.8% ruin, lowest of nine, PBO 0.00, replicated across
                    two resolutions and two datasets
1/ATR sizing        ~5pp of ruin, and NO parameter worth tuning — exponent
                    flat k=1..2, window flat 5..240 min
size is everything  1 -> 2 contracts is 9x ruin. Every technique tested all
                    night is worth 1-5pp; the second contract is worth 27
frequency           every popular technique acts through trade count, and its
                    sign follows the sign of its effect on trade count
```

## 74.4 The methodological findings, which are the real output

```
research/67-vpin.md  better prediction != better decision. TWICE (GBM, VPIN).
          ATR wins because it is MEASURED, not estimated — it pays no
          parameter-error noise penalty
research/72-pbo.md  PBO would NOT have caught this project's dead signal (0.01,
          "acceptable"). DSR would have (0.019). They answer different
          questions and only DSR addresses this project's failure mode
research/73-dsr-gate.md  SEARCH IS SELF-LIMITING. At 13,824 trials the bar is an annualised
          Sharpe of ~5.6. The damage was done by the 100th configuration.
          No more sweeps — one pre-registered test, once
```

## 74.5 Two explanations of mine that failed

Worth listing separately, because the project's habit is to record only
results:

- **research/67-vpin.md §67.5** — I proposed that fitted features hurt because their
  estimates shrink. That predicts over-adapting should help. It does not
  (k=1 and k=1.5 are identical across five seeds). Explanation withdrawn.
- **research/72-pbo.md §72.5** — I claimed mechanical results replicate and fitted ones
  do not, on PBO evidence. Then PBO passed the known-dead volume signal.
  Claim withdrawn 29 minutes after publication.

Both replacements were tested before being asserted. One survived (§67.6,
noise), one is bounded (§67.7 shows it does not transfer to parameter choice).

## 74.6 The live trade

5 lots MNQ long, 09:35 ET, stop 52 ticks, target 341. **P(green) 14.63%**,
verified three independent ways. Side re-checked at 1-minute resolution
(research/57-the-one-shot.md §57.9, correcting a caveat attached to the wrong configuration);
instrument re-checked against MES/MYM/M2K (research/71-instrument-choice.md, MNQ better by 4-5pp);
bold-vs-divided re-checked (research/70-the-long-asymmetry.md §70.5, bold optimal).

It is still a 1-in-7 bet on an account with $154.58 of room, and none of the
above changes that.
