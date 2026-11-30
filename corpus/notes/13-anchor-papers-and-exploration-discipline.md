# 13. Anchor Papers, and How to Overfit on Purpose Without Lying to Yourself

An anchor paper is one with **published numbers you can try to hit**. Its value
is that you know what the answer should be, so a mismatch localises a bug in your
pipeline rather than leaving you guessing.

---

## 13.1 🎯 The primary anchor — and it hands you a live hypothesis

**Mesfin, *Structural Limits of OHLCV-Based Intraday Signals in MNQ Futures: A
Systematic Falsification Study*** — arXiv:2605.04004, submitted 5 May 2026,
revised 13 July 2026. Same author as the LSTM/GBM paper in `03`.

| | |
|---|---|
| Instrument | **MNQ** |
| Data | 5-minute OHLCV, **947 trading days**, 2021–2025 |
| Tested | **14 intraday momentum signal families** |
| Validation | out-of-sample walk-forward |
| Criteria (all four required) | T ≥ 2.0 · ≥30 trades · positive net after **2-point round-trip friction** · consistent across years |
| **Result** | **Zero strategies met all four** |
| Gross returns | max **0.07 to 1.50 points per trade** — below the 2-point friction bar |

Reported individual results worth noting:
- RTH Confluence Signal: **T = 5.83, +15.77 pts mean, N = 538**
- London Session Signal B: **T = 5.15, +5.77 pts mean, N = 289**
- Gap continuation short: T = 3.23, +14.52 pts, **N = 22** — failed the sample-size bar

⚠️ **Read that tension carefully.** Signals with T = 5.83 and +15.77 pts mean on
N = 538 clear three of the four criteria comfortably. The paper still reports zero
overall passes, which implies they failed **year-consistency** — or that the
abstract and the per-signal table are describing different tranches. **Read the
paper itself before building on those two numbers.** I am working from a fetched
summary, not the full text, and this is exactly the kind of detail that does not
survive summarisation.

### The actionable discrepancy

The paper assumes **2 points of round-trip friction**. That is 8 MNQ ticks =
**$4.00 per contract**.

Our verified figure (`11`, `harness/costs.py`) is **$1.22 in fees**, plus
slippage:

| Cost basis | $ / RT | Points |
|---|---|---|
| Paper's assumption | $4.00 | **2.00** |
| Verified fees + 1 tick slip | $1.72 | **0.86** |
| Verified fees + 2 ticks slip | $2.22 | **1.11** |

**The paper's friction bar is roughly 2× the real one.** Signals reporting gross
returns of 1.50 points/trade are −0.50 under its assumption and **+0.39 to +0.64
under ours.**

> **Hypothesis worth testing first: re-run the paper's own signal families at
> verified costs.** Some that failed a 2-point hurdle may survive a 0.86-point
> one. This is not overfitting — it is correcting a wrong input on a published,
> pre-specified signal set, which is the cleanest hypothesis in this whole file.

Caveat: their 2 points may embed a deliberately conservative slippage assumption
for market orders at size. That is defensible. Test both.

## 13.2 The effect anchor — Market Intraday Momentum

**Gao, Han, Li & Zhou, *Market Intraday Momentum*, Journal of Financial
Economics (2018).** SSRN 2440866.

| | |
|---|---|
| Data | S&P 500 ETF, high-frequency, **1993–2013** |
| Finding | the **first half-hour return** (previous close → 10:00 ET) predicts the **last half-hour return** (15:30 → 16:00 ET) |
| R² | **~1.6%** base · **2.6%** combined with the 12th half-hour · **3.3%** when first half-hour volatility is high |
| Stronger on | volatile days · high-volume days · recession days · **macro news release days** |
| Generalisation | holds for ten other actively traded domestic and international ETFs |

**Why this is the right effect anchor:** it is the best-documented intraday
directional effect in this asset class, it is conditioned on *volatility* — which
`02` §2.5 says is the forecastable quantity — and it has specific R² targets.

**Why to be sceptical:** the sample ends in 2013, and §13.1 tested momentum
families on MNQ 2021–2025 and found nothing survive costs. Treat Gao et al. as
*the hypothesis*, and 2605.04004 as *the recent falsification of it on your
instrument*. The gap between them is the actual research question.

## 13.3 The decay prior — how fast should you expect this to die?

**Falck, Rej & Thesmar, *Why and how systematic strategies decay***
(arXiv:2105.01380):

- **Publication year alone explains 30% of the variance** in Sharpe decay.
- **Every year, newly published factors decay 5 percentage points more.**
- Overfitting proxies — number of computational steps to build the signal,
  sensitivity to outliers — add **15% more explanatory power**.
- Decay is driven **more by statistical overfitting than by crowding**.

Two direct consequences for your design:

1. **Signal complexity is a decay predictor.** More computational steps → more
   decay. That is an empirical argument for the simple rules in `06`, not just an
   aesthetic one.
2. A 2018-published effect carries a **large** expected decay by 2026. Combined
   with McLean–Pontiff's 26% out-of-sample haircut (`08` §8.2) and Chen,
   Lopez-Lira & Zimmermann's more optimistic ~50%-remains finding, budget for
   **roughly half the published effect at best.**

Gao et al.'s 1.6% R² haircut by half is ~0.8%, which against a 0.86-point cost
hurdle is very tight. That arithmetic, not pessimism, is why §13.1's cost
correction matters more than finding a new signal.

---

## 13.4 Overfitting on purpose — the discipline that makes it legitimate

Deliberately overfitting to get a directional read is **fine and useful** — it is
just exploratory data analysis, and every real research programme does it. It
becomes self-deception only when exploratory output is reported as validation.

The rule that keeps it honest:

> **Overfitting is legitimate for GENERATION and fatal for VALIDATION.**
> The two must run on disjoint data, and the exploration must be paid for in the
> trial count.

### Concrete data partition

| Tranche | Range | Rules |
|---|---|---|
| **Exploration** | 2021 – 2024 | Overfit freely. Sweep parameters, eyeball charts, chase patterns. No result here is evidence of anything. |
| **Validation** | 2025 – H1 2026 | Purged walk-forward only. Each hypothesis tested **once**. |
| **Vault** | H2 2026 → present | **Touched exactly once, ever**, at the very end. Looking twice destroys it permanently. |

The vault is the part people skip and the only part that gives you a genuinely
clean read. Once you have looked, you cannot un-look.

### Paying for the exploration

Every configuration touched during exploration **counts toward `n_trials`** in
`deflated_sharpe()`. This is the mechanism that makes deliberate overfitting
safe: you may look at anything you like, provided the eventual significance bar
rises to match how much you looked.

Recall `harness/stats.py`: E[max Sharpe] over 100 trials is **2.53σ**. Sweep 500
parameter combinations in exploration and your validation-stage bar becomes
brutal — correctly so.

**Practical requirement: log every configuration automatically, not manually.**
Nobody honestly remembers how many variants they tried, and the bias always runs
one way.

### What "20% overfit" should mean in practice

Not "accept 20% worse rigour." Rather:

1. Explore freely on 2021–2024 to **generate** a small number of hypotheses.
2. **Write each one down before testing it** — the pre-registration gate in `04`.
3. Test on 2025–H1 2026 with purged walk-forward, DSR carrying the *honest*
   trial count.
4. Anything that survives goes to the vault **once**.
5. Expect nearly all of it to die. §13.1 tested 14 families and passed zero.

The single best use of exploration time is not inventing new signals — it is
**re-testing §13.1's published families at verified costs**, because that
hypothesis is already pre-specified by someone else, which makes its trial count
one.
