# 10. LLM as Analyst — a research design that actually produces valid inferences

## 10.1 Conceding the point

My position in `09` §9.0 was broader than my own reasoning supported. I argued the
LLM cannot be *in the decision path*, then wrote "don't attach me," which is a
different and larger claim. The proposal here — ingest logs after a window of
trading, produce reports, generate research data — is precisely the role I listed as
legitimate in that same section. The objection does not apply to it.

**The distinction I collapsed, stated properly:**

| | Role | Verdict |
|---|---|---|
| **In the loop** | Decides or modifies orders in real time | **No.** Non-deterministic, unbacktestable, cannot clear the gates in `04`, and squarely in the path of the "unfair technology" clause. |
| **On the loop** | Reads what already happened; reports, analyses, generates hypotheses | **Fine.** Touches no order, so it touches no gate. |

**Governing principle, which permits everything you described:**

> Anything an LLM produces must pass through the deterministic validation gates
> before it can influence an order. Generate freely; validate mechanically.

Under that rule the LLM can write code, propose features, read logs, score news,
and draft reports. What it cannot do is be the last thing before a fill.

---

## 10.2 The reframe that makes this statistically tractable

The framing — LLMs as a *statistically and semantically incorrect* modality worth
studying anyway — is the right one, and it has a consequence worth making explicit.

**If the object of study is the LLM rather than the market, the sample-size wall in
`08` §8.3 does not apply.**

That wall exists because market outcomes are one realisation of an enormously noisy
process: 1,716 trades to detect a $6/trade edge. But:

> **The market gives you one path. The LLM gives you unlimited resampling.**

You can query the model 200 times on the same historical window. You cannot re-run
March 2024. So the tractable experiments are the ones where the LLM's own behaviour
is the dependent variable — and those need dozens of samples, not thousands of trades.

This is the single most useful structural insight for the study: **measure the
instrument, not the market.**

---

## 10.3 Four experiments, cheapest and highest-value first

### E1 — Training-data contamination (run this first)

**The highest-value experiment available, and almost nobody runs it.**

An LLM scoring historical market data has very likely read that data's aftermath in
training. Every LLM backtest is fiction until this is measured.

- **Design:** matched task on windows *before* and *after* the model's training
  cutoff. Same instrument, same prompt, same market regime as far as possible.
- **Metric:** performance gap between pre- and post-cutoff windows.
- **Interpretation:** any systematic pre-cutoff advantage *is* contamination,
  quantified. A large gap invalidates every pre-cutoff result you will ever produce.
- **Cost:** free. No trading required. Pure historical data.
- See arXiv:2605.24564 on look-ahead bias in LLM backtesting.

If E1 shows heavy contamination, that is a **publishable-quality negative result** and
arguably the most valuable thing this project could produce.

### E2 — Self-consistency

- **Design:** same input, same prompt, N = 50 samples at fixed temperature.
- **Metric:** rate of agreement with itself; distribution of stated confidence.
- **Why it matters:** a model that disagrees with itself 40% of the time on identical
  input has an internal noise floor that bounds any signal it could carry. Measure
  the floor before looking for signal above it.
- **Cost:** free, and needs no market outcome at all.

### E3 — Framing sensitivity

- **Design:** identical underlying data presented differently — OHLCV table vs
  narrative summary vs rendered chart vs indicator values. Same question.
- **Metric:** how often the call flips with presentation alone.
- **Why it matters:** if the answer depends on formatting, the model is responding to
  presentation rather than to the market. This is a *defect measurable without any
  outcome data*, which makes it exceptionally cheap.

### E4 — Calibration

- **Design:** collect stated confidences, bucket them, compare to realised frequency.
- **Metric:** reliability diagram; Brier score.
- **Why it matters:** calibration is far cheaper to measure than edge. You need
  outcomes, but you are testing whether "70%" means 70% — not whether the model beats
  a cost hurdle. Hundreds of observations, not thousands.
- **Useful even if the model has no edge:** a well-calibrated model with zero edge is
  still a usable *sizing* input (`08` §8.1b — size by agreement).

**Note the ordering.** E1–E3 need no live trading whatsoever. Run them before
spending anything. If E1 fails badly, the live phase may not be worth funding.

---

## 10.4 Blinding — non-optional if the reports are to mean anything

If I read a log with P&L visible, the analysis is contaminated by outcome bias. A
losing trade looks like a bad decision and a winning one looks like a good decision,
regardless of what the decision actually was.

**Protocol:**
1. Stage 1 — review decisions with **outcomes withheld**. Score decision quality
   against the pre-registered rules only: was the setup valid, was sizing correct,
   did the governor behave?
2. Stage 2 — reveal outcomes. Analyse *residuals*: where did good decisions lose and
   bad decisions win?
3. Never revise a Stage 1 score after Stage 2.

This is standard practice in decision research and it costs nothing but file
discipline. Without it, every report is hindsight narration.

---

## 10.5 Log schema — capture this from trade one

Anything not logged at execution time is unrecoverable. Per trade, minimum:

```
timestamp_decision      when the signal fired (not when you noticed)
timestamp_submit        order sent
timestamp_fill          fill received
symbol, side, qty
price_intended          what the model wanted
price_filled            what you got          -> slippage, the key unknown
stop_intended / stop_filled
mll_room_at_entry       dollars to liquidation (research/05-topstep-constraints.md)
day_pnl_at_entry        for consistency-cap attribution
atr_at_entry, vol_regime, minute_of_day
signal_id, param_set_id, ensemble_agreement
llm_call_id             if any LLM output informed this (nullable)
llm_confidence_stated
governor_vetoes[]       what the risk layer blocked and why
exit_reason             target / stop / governor / flatten / manual
```

Two fields do disproportionate work: **`price_intended` vs `price_filled`** finally
replaces my assumed $2.00 round-turn cost with a measured one, which recalibrates
every table in `07`; and **`governor_vetoes[]`** tells you what the risk layer
prevented, which is the only direct evidence that the component with the actual edge
is working.

---

## 10.6 The economics, priced as data rather than as a wager

At **$85/attempt**, expected cost to *pass* (from `attempt_economics.py`):

| Win rate | Edge/trade | Pass rate | E[attempts] | E[cost to pass] | P(pass within 3) |
|---|---|---|---|---|---|
| 38.0% | −$9.00 | 1.4% | 72.2 | $6,137 | 4.1% |
| 40.0% | −$4.00 | 6.5% | 15.4 | $1,308 | 18.3% |
| **41.6%** | **$0.00** | **16.8%** | **5.9** | **$506** | **42.4%** |
| 44.0% | +$6.00 | 45.3% | 2.2 | $188 | 83.6% |
| 48.0% | +$16.00 | 90.0% | 1.1 | $94 | 99.9% |

**But the research framing changes the arithmetic entirely.** If the goal is passing,
a failed attempt is $85 wasted. If the goal is data, **a failed attempt is a completed
experiment** — you get a full month of live execution logs either way, and that data
is otherwise unobtainable because there is no free Practice access and no sandbox
(`09` §9.1).

| | Cost | Yield |
|---|---|---|
| Pilot (1 mo) | $85 | ~21 sessions, ~126 trades |
| One quarter | $255 | ~63 sessions, ~378 trades |
| Half year | $510 | ~126 sessions, ~756 trades |

**Set expectations against `08` §8.3:** ~126 trades/month against a 1,716-trade
detection requirement means **live P&L will not answer "does this work" within any
realistic budget.** It will answer fill quality, slippage vs model, latency,
rule-interaction bugs, and governor behaviour — all of which are real research
outputs. **Design the study around those. Do not design it around P&L.**

---

## 10.7 One correction on where the top-5% asymmetry comes from

The premise that luck plus insider trading explains top-decile outcomes is half right,
and the half that is wrong matters for the research design.

**Luck: confirmed, and quantified in this file.** At exactly zero edge, 16.9% of
traders pass a Combine (`05` §5.6). A meaningful share of any "successful trader"
population is survivorship, not skill. That is the correct instinct.

**Insider trading: largely not the mechanism here.** Insider trading is a
single-name equity phenomenon — material non-public information about a *company*.
There is no equivalent inside information about the Nasdaq-100 index level; advance
access to macro releases exists but is rare and heavily policed. In index futures,
the professional advantage is structural rather than informational:

- **Latency and colocation** — the sub-second order-flow effects in `02` §2.3 are
  reachable with infrastructure Topstep explicitly forbids you.
- **Data depth** — full order book and options positioning, not 5-minute bars.
- **Capital structure** — and this is the big one.

**A professional firm does not trade under a $2,000 trailing drawdown.** With the
identical signal, the constraint difference alone moves survival probability enormously
— that is the entire finding of `05` §5.6. **The asymmetry you are up against in this
specific arena is mostly capital and constraint, not information.**

Why this matters for the research: it means the interesting question is not "can an
LLM find information others lack" — it almost certainly cannot. It is **"can semantic
augmentation and rapid hypothesis-generation partially compensate for a structural
capital disadvantage?"** That is a sharper question, it is honest about the
mechanism, and E1–E4 are designed to answer parts of it.
