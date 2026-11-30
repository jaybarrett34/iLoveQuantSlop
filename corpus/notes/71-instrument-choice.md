# 71. The $154.58 did not have to be spent on MNQ

2026-09-08 ~03:30 CT. The one-shot is on MNQ because MNQ is what the account
trades, and that was never tested against the alternative. Four micro
equity-index futures are available on the same account with the same rules.
Same objective, same cushion, same entry, size optimised per instrument:

```
  sym  lots  stop pts  targ pts  stop/ATR  P(green)      n
  MNQ     5     13.85      85.2      1.07    14.93%    998
  MES     8      2.62      21.4      1.06    10.92%    998
  MYM     8     32.21     213.8      1.55     9.62%    998
  M2K     8      3.22      21.4      1.13    10.92%    998
```

**MNQ is better by 4.0 to 5.3 percentage points.** That is a larger effect
than the side choice (1.6pp, research/70-the-long-asymmetry.md), the bold-vs-divided choice (0.6pp,
§70.5), and the slippage buffer (0.9pp) combined.

## 71.1 Why, and it is not volatility matching

The stop-to-ATR ratio is nearly identical across MNQ, MES and M2K (1.06-1.13),
so the geometries are equivalently scaled against each instrument's own
volatility. MYM is the outlier at 1.55 and is worst, which fits — but it does
not explain the MNQ/MES gap where the ratios match to two decimals.

The explanation is **cost**, and specifically the number of contracts required:

```
        lots   fees      4-tick slippage    total burn   % of cushion
 MNQ       5   $6.10           $10.00          $16.10        10.4%
 M2K       8   $9.76           $16.00          $25.76        16.7%
 MYM       8   $9.76           $16.00          $25.76        16.7%
 MES       8   $9.76           $40.00          $49.76        32.2%
```

MES burns **a third of the entire cushion** before the trade begins, because
its tick is worth $1.25 against MNQ's $0.50. MNQ needs only 5 contracts to put
$845 within reach because it carries the most dollar-volatility per contract,
and fewer contracts means less of everything that is charged per contract.

## 71.2 The general rule

> For a fixed-dollar goal-reaching bet against a fixed cushion, choose the
> instrument with the **highest dollar-volatility per contract**. It minimises
> the contract count, and every cost in this game — commission, exchange fee,
> and slippage — is levied per contract while the target and the cushion are
> not.

This is the same frequency/cost mechanism as research/66-trade-management.md §66.6 and research/58-brackets-resolved.md,
appearing a fourth time in a new place. There the lever was trades per day;
here it is contracts per trade. Both multiply the only quantity that reliably
comes out of the account.

## 71.3 What it does not say

MNQ being best for THIS bet says nothing about which instrument is best to
trade generally — that would be the edge question, and there is no edge in any
of them (research/47-the-guru-sweep.md, research/49-cross-sectional.md). It is a statement about spending a small fixed
cushion efficiently, and it happens to validate a choice that was made for the
wrong reason.

Trials: 4 instruments x 8 sizes = **32**. Ledger ~13,795.
