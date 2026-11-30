# 16. Null-Reproduction Gate — Results

Run 2026-08-27 on `data/mnq_5m_continuous.json` (353,742 5-min bars, 1,245
usable RTH sessions, 2021–2025). Scripts: `null_gate.py`.

## 16.1 Headline

**The gate initially FAILED, and that was worth every minute.** It surfaced one
real bug in my code and one real weakness in the gate's own specification.
Final position: **the harness is sound; the effect is real but untradable.**

## 16.2 Bug found: a 5-minute look-ahead

`featurise()` selected bars with `et.time() <= CUT`, which **includes the 10:30
bar**. That bar spans 10:30–10:35, so its high, low, close and volume are all
*future* information at the 10:30 decision point. Nine of ten features leaked.

Worth **+2.25pp** of entirely fake accuracy (58.52% → 56.27%).

This is precisely the off-by-one-bar error `04` §4.4 names as *"the single most
common source of fake backtest alpha"* — found in my own code, by my own
acceptance test, on day one. Fixed to `< CUT`.

## 16.3 Confounds ruled out

| Suspect | Test | Result |
|---|---|---|
| Class-balance drift | base rate per OOS window | 51.1 / 51.1 / 55.0% vs 52.4% global — **not the cause** |
| Always-predict-majority | compare to always-majority per window | model beat it by +9.3pp in OOS1 — **not the cause** |
| Back-adjustment artefact | rerun on **raw** front-month prices | edge identical, **+3.53pp both** — not the cause |

## 16.4 What the effect actually is

A zero-fitting rule — *long at 10:30 ET if the first hour was up, else short,
exit at the close* — beats the base rate by **+3.53pp**. That is **intraday
momentum**, the Gao/Han/Li/Zhou (JFE 2018) effect, showing up on MNQ.

**But it decays to nothing:**

| Year | Edge vs that year's base rate |
|---|---|
| 2021 | +4.38pp |
| **2022** | **+9.60pp** |
| 2023 | +1.21pp |
| 2024 | +2.41pp |
| **2025** | **+0.00pp** |

Concentrated in 2022 — the most volatile year, exactly where Gao et al. say the
effect is strongest — and gone by 2025. Textbook alpha decay (`08` §8.2).

## 16.5 Why it still fails the bar

| Test | Result | Verdict |
|---|---|---|
| Gross, net of verified $1.72 costs | +11.35 pts/trade, **t = +2.33** | passes naively |
| **Beta-adjusted** (paired vs always-long) | +9.44 pts, **t = +1.45** | **FAILS T ≥ 2.0** |
| **Deflated Sharpe**, 20 trials | **DSR = 0.667** | **not established** |
| Deflated Sharpe, 100 trials | DSR = 0.422 | likely selection bias |

Two independent reasons it doesn't clear:

1. **Beta.** Always-long from 10:30 to close earns +2.77 pts. The paired
   difference between momentum and always-long has t = 1.45 — the "skill" is
   not separable from simply being long an index that rose.
2. **Multiple testing.** I ran ~10–20 variants today. At 20 trials the DSR is
   0.667, well under the 0.95 line.

Note the raw t of +2.33 is *inflated by lower variance*, not by a more reliable
mean — momentum switches sides, so it has less exposure than always-long. That
is the kind of thing a Sharpe comparison hides and a paired test exposes.

## 16.6 Reconciliation with the literature

Everything is consistent once stated carefully:

- **Gao et al. (2018)** documented intraday momentum → **I reproduce it.**
- **arXiv:2605.04004** found 14 momentum families untradable under T ≥ 2.0,
  ≥30 trades, net-positive, year-consistent → **I also fail those**, on beta
  adjustment and deflation.
- **arXiv:2605.17724** reported ~50–51% accuracy → my pooled accuracy is
  higher, but their setup differs (944 vs my 1,245 sessions, their own feature
  design, possibly a different session convention). **I cannot fully reconcile
  the accuracy figure without the full text** and am not going to pretend
  otherwise.

## 16.7 The gate's own spec was too weak

My original gate tested **pooled accuracy versus a global base rate**. That is
weaker than either paper's criteria. A correct gate must also require:

- per-year consistency (the paper's 4th criterion)
- net profitability after verified friction
- **beta adjustment** — compare against always-long, not against zero
- **DSR with an honest trial count**

All four are now in `null_gate.py`. The lesson generalises: *an acceptance test
is only as strong as its weakest criterion*, and a gate that passes a known-null
setup for the wrong reason is worse than no gate.

## 16.8 Standing conclusions

1. **The harness does not manufacture edge from noise** — the synthetic
   null-case tests still pass, and every apparent edge here traced to either a
   real bug (fixed) or a real-but-decaying market effect.
2. **Intraday momentum is present in MNQ 2021–2025 and dead by 2025.**
   Do not build on it.
3. **Beta adjustment is mandatory** for any long/short intraday rule on a
   trending index. Without it, +2.77 pts of drift masquerades as skill.
4. The verified $1.72 cost is **not** what saves this strategy — it fails at
   both 0.86 and 2.00 points of friction. The `13` §13.1 cost hypothesis is
   still worth testing on other signal families, but it does not rescue this one.
