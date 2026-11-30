# 34. Crypto branch — scoping, literature, connectors, and the cost wall

2026-08-28. Branch of the futures investigation, prompted by: *does any of
this carry to memecoins?* Budget allotted: $20. **Spent so far: $0**, and I
do not expect to need it — see §34.3.

## 34.1 The cost wall — read this before anything else

The single most valuable finding of the futures leg (research/32-exit-slippage-was-never-measured.md) was that
execution cost was measured on one leg of a two-leg trade, and the unmeasured
leg was 10× larger. `crypto/costs.py` applies that lesson up front. Round
turn = LP fee (both legs) + price impact (both legs, constant-product) + gas.

```
    trade     pool liq    cost $      bps  breakeven move
      100        5,000      8.23      823           8.23%
      100       50,000      1.34      134           1.34%
      100      500,000      0.62       62           0.62%
      100    5,000,000      0.55       55           0.55%
    1,000        5,000    576.47    5,765          57.65%
    1,000       50,000     81.96      820           8.20%
    1,000      500,000     13.01      130           1.30%
    1,000    5,000,000      5.84       58           0.58%
```

For comparison, MNQ: **$1.22 round turn on ~$<REDACTED> notional = 0.2 bps.**

So DEX memecoin execution is **275× to 28,000× more expensive** than the
instrument where we could not find an edge that survived $1.22.

**A $1,000 trade in a $5,000-liquidity pool needs a 57.65% move to break
even.** That is not a strategy constraint, it is a wall. Everything below is
written knowing this.

Design consequence, immediately: **position size is bounded by pool depth,
not by risk appetite.** The futures work had size as a free parameter; here
it is the dominant cost term. Trade small in deep pools or do not trade.

## 34.2 What the literature says

### Memecoins specifically
- **arXiv:2507.01963** *A Midsummer Meme's Dream: Investigating Market
  Manipulations in the Meme Coin Ecosystem* — the anchor paper for this
  branch. Manipulation is the base case, not the exception.
- **arXiv:2601.22185** *MemeChain: A Multimodal Cross-Chain Dataset for Meme
  Coin Forensics* (Jan 2026) — describes the segment as *"the most active yet
  least observable"*, with *"extreme churn, minimal project commitment, and
  widespread fraudulent behaviour."* Recent, and a dataset.
- **arXiv:2512.00377** *Measuring Memecoin Fragility* — a fragility metric.
  The closest thing to a usable risk quantity in this literature.
- **arXiv:2601.08641** *Resisting Manipulative Bots in Meme Coin Copy
  Trading* — copy trading is *"the dominant entry strategy"* and is an
  exploitable attack surface. Relevant because copy-trading is the obvious
  naive approach and is explicitly adversarial.

### Pump-and-dump — a mature detection literature
- **arXiv:1811.10109** *The Anatomy of a Cryptocurrency Pump-and-Dump Scheme*
  — the foundational empirical study.
- **arXiv:2005.06610** *Pump and Dumps in the Bitcoin Era: Real Time
  Detection* — real-time detection, i.e. a live signal, not post-hoc.
- **arXiv:2503.01686** *Perseus: Tracing the Masterminds* — attribution.
- **arXiv:2306.02148** *The Role of Twitter in Cryptocurrency Pump-and-Dumps*
  — connects social data to the event, which is the sentiment thread from
  research/08-crowd-dynamics-variance-and-decay.md in a market where it plausibly matters more.

### Rug pulls — this is the risk framework, and it is a different one
- **arXiv:2603.24625** *From Hype to Collapse: Investigating Rug Pull Scams on
  Solana* (Mar 2026) — Solana-specific, current.
- **arXiv:2504.07132** *SolRPDS: A Dataset for Analyzing Rug Pulls in Solana
  DeFi* — labelled dataset.
- **arXiv:2506.18398** *RPHunter: code-and-transaction fusion analysis*
- **arXiv:2403.16082** *SoK: Comprehensive Analysis of Rug Pull Causes,
  Datasets, and Detection Tools* — start here; it is the survey.
- **arXiv:1902.06976** *The Art of The Scam: Demystifying Honeypots*

### MEV — why slippage is not the right model
- **arXiv:2207.11835** *Towards a Theory of Maximal Extractable Value I:
  Constant Function Market Makers* — the theory piece.
- **arXiv:2405.17944** *Remeasuring the Arbitrage and Sandwich Attacks of MEV*
  — measurement.
- **arXiv:2603.07716** *SoK: The Evolution of MEV, From Miners to Cross-Chain*
  (Mar 2026) — the current survey.

### Volatility forecasting — the one branch that replicated for futures
research/03-modeling-approaches.md §3.2 concluded volatility/volume forecasting is the supported branch
and direction prediction is not. That conclusion should transfer.
- **arXiv:2508.15922** *Probabilistic Forecasting Cryptocurrencies Volatility:
  From Point to Quantile Forecasts* — quantile rather than point forecasts,
  which is the right shape for sizing.
- **arXiv:2511.20105** *Multivariate Forecasting of Bitcoin Volatility with
  Gradient Boosting*
- **arXiv:2405.02087** *Testing for an Explosive Bubble using High-Frequency
  Volatility* — a formal bubble test. Directly relevant to entering a pump.

### Cross-sectional structure — the one genuine ADVANTAGE over futures
research/03-modeling-approaches.md §3.1 flagged that we had no cross-section on a single futures
contract, and that cross-sectional problems are meaningfully easier than
single-instrument direction. **Crypto restores the cross-section.**
- **arXiv:1904.00890** *Momentum and liquidity in cryptocurrencies*
- **arXiv:2510.14435** *Cryptocurrency as an Investable Asset Class* — seven
  stylized facts, empirical asset pricing lens.
- **arXiv:2211.13274** *Investor base and idiosyncratic volatility* — uses
  subreddit follower change as a proxy for investor base.

This is the strongest reason to look at all: the structural objection that
made the MNQ problem hard (absolute prediction on one instrument) is relaxed
when you can rank thousands of tokens.

## 34.3 Connectors — tested, not assumed

| source | key needed | result |
|---|---|---|
| **GeckoTerminal** (DEX OHLCV) | no | ✅ HTTP 200, 5-min bars |
| **DexScreener** (pair search) | no | ✅ HTTP 200 |
| **CoinGecko** free tier | no | ✅ HTTP 200 |
| **Jupiter** price (Solana) | no | ✅ HTTP 200 |
| Binance klines | no | ❌ HTTP 000 — geo-blocked |
| Bybit klines | no | ❌ HTTP 403 — CloudFront geo-block |

The two CEX sources are unavailable from a US IP, and **going around that with
a VPN is not an option** — Topstep bans VPNs outright and the futures account
is on the same machine (research/05-topstep-constraints.md §5.5). The DEX sources are the ones that
matter for memecoins anyway.

**Cost so far: $0.** Everything needed for backtesting and observation is
free. The $20 is unspent and I would hold it — the binding constraint is not
data access.

## 34.4 The fake-volume problem, observed in the first query

Pulling the top Solana pools by volume, unprompted:

```
pool          24h vol $      liq $     chg24h
CASH / USDC  10,339,822          0      0.148
PINK / SOL   16,334,002    241,110 10400.772
```

**$10.3M of 24-hour volume against $0 of liquidity.** That is arithmetically
impossible in a real pool. And `PINK` at +10,400% on $241k of liquidity is a
pump in progress.

This matters more than it looks. **Our entire futures entry rule is a volume
filter.** In this market, volume is the number most cheaply fabricated —
there are bots whose only job is to manufacture it. Any signal ported over
from the futures work would be reading a field that an adversary controls.

First screen, therefore, before any strategy work: **volume/liquidity
plausibility.** A pool whose reported volume is a large multiple of its
reserves is either wash-traded or so thin that §34.1's cost table forbids
trading it. Both are exclusions.

## 34.5 What transfers, honestly

**Transfers well** — the methodology, which is most of the value here:
purged walk-forward, DSR/PBO, counting trials against a noise ceiling,
MAE-aware backtesting, broker-is-truth (chain-is-truth) reconciliation,
optional stopping, and above all measuring BOTH execution legs before
believing anything.

**Does not transfer** — the signal itself, the cost model, the Combine math.

**Actively breaks:**
1. *Volume as an input* — §34.4.
2. *Rug pulls* — every risk construct here assumes you can exit. A honeypot
   is not a drawdown, it is a zero at no price. No stop or governor helps.
3. *MEV is an adversary, not friction* — your order is visible before it
   settles and can be sandwiched deliberately. Model as a hazard, not a fee.
4. *Long-only* — the `t_beta_adj ≡ 0` trap (research/26-audit-critical.md) took three attempts to
   fix with shorts available. Long-only during a drift regime is exactly the
   setup where exposure reads as alpha.

**And the statistics degrade.** Simulated max-t over 1,000 zero-edge trials:

```
gaussian            3.39   (matches the ~3.4 validated in research/28-search-exhausted.md)
student-t(2.5)      3.23
lottery (1% x50)    2.20
```

Lottery-shaped payoffs do not produce *more* false positives — they make the
t-statistic **uninformative in both directions**. A real edge with that payoff
shape also scores ~2. So the instrument this project was built around loses
its calibration, and the replacement is bootstrapped CIs on the mean or
direct modelling of the payoff distribution.

## 34.6 Proposed scope, in priority order

Given §34.1, directional memecoin trading is not the place to start. What is
defensible:

1. **Observation only, no capital.** Build the collector, log pools and
   labels, and accumulate data. Costs $0 and is the prerequisite for
   everything else.
2. **Replicate the screens, not the strategies.** Rug-pull and wash-volume
   detection have labelled datasets (SolRPDS, MemeChain) and published
   baselines. That is a *checkable* research question with ground truth —
   unlike edge, which we spent 3,440 trials failing to establish.
3. **Cross-sectional volatility ranking**, per §34.2 — the one place crypto is
   structurally easier than MNQ, and an extension of the branch that already
   replicated.
4. **Directional entry: not yet.** Not until 1–3 say something, and not at any
   size the cost table forbids.

## 34.7 Standing constraints for this branch

- **No VPN, ever.** Topstep bans it and the futures account shares this
  machine. That permanently forecloses the geo-blocked CEX sources.
- **The futures bot's risk machinery does not extend here.** Separate
  capital, separate accounting, no shared governor.
- **Pre-register before testing**, same as research/13-anchor-papers-and-exploration-discipline.md. The crypto data is
  larger and noisier, so the trial count inflates faster and the noise
  ceiling is harder to beat.

---

## 34.8 First 30 hours — my own sampling frame was wrong

Added 2026-08-30 after the collector had run overnight.

```
observations 3,031   distinct pools 98   span 30.4h
tradeable universe (all screens passed): 21 / 98
median round-turn cost 96 bps = 0.96% breakeven move
POOLS THAT VANISHED: 0
```

Zero vanished — but also:

```
pools in the first tick still present in the last:  4/40 (10%)
```

**90% churn and zero deaths.** Those pools did not die, they got quieter and
fell out of the top-40. Which exposes the flaw: **sampling top-by-volume
selects pools that have already survived.** A pool only enters that frame
after it has attracted volume. Rug pulls happen in newborn pools with $1–5k
of liquidity, and that frame structurally cannot see them.

This is precisely the survivorship bias flagged as a risk in §34.5, and it
appeared in my own collector inside 30 hours. Noting it because the pattern
is now familiar: the error was in the *sampling*, not the analysis, and no
amount of care downstream would have caught it.

**Fix:** `new_pools` sampling added. Newborns look like this:

```
pool                     liq $   vol24 $     age
孙割爱情故事 / SOL             0       716    0.0h
Big Boobs / USDC         4,802        52    0.0h
PUMP / SOL               2,347     3,114    0.0h
NODEBT / SOL            21,178        76    0.1h
```

Almost all are untradeable by §34.1 (thin pools ⇒ 800+ bps round turn). That
is fine — **this is the research population, not a tradeable one.** The point
is to hold them from birth to outcome so the outcome becomes a label.

The watchlist now prioritises by age rather than recency: newborns arrive
~20 per tick, so a "last N seen" list dropped a pool within the hour, long
before it could rug. It now follows unresolved pools under 72h old holding
at least $1,000 — below that the pool is already dead and following it spends
budget to watch nothing.

## 34.9 Rate limit — measured, not assumed

The documented free-tier limit is 30 calls/min. What this IP actually gets:

```
burst, 1s apart:      429 on call 4        (3 calls, then throttled)
10 calls, 6s apart:   3 of 10 throttled
10 calls, 10s apart:  1 of 10 throttled
```

So roughly **6 calls/min sustainable, with strays regardless.** Budget is now
1 top page + 1 new_pools + 4 follow chunks, spaced 10s — six calls, ~56s per
tick, zero 429s observed. Do not raise these without re-measuring.

Worth stating because I did the usual thing first: assumed the documented
number, wrote the backoff around it, and got 6 retry storms per run before
measuring. The measurement took two minutes.

---

## 34.10 The rug signal is COLLAPSE, not disappearance

2026-08-30, 41.7h of collection. I reported "POOLS THAT VANISHED: 0" for two
days. That number was measuring nothing.

**GeckoTerminal does not delete rugged pools.** They stay in the API with
their liquidity drained. So a detector waiting for absence never fires, and
the honest reading of my own report was not "no rugs happened" but "my screen
cannot see rugs." Measured properly, from peak-to-last liquidity:

```
LIQUIDITY COLLAPSES (>80% off peak): 185 of 597 re-polled pools  = 31.0%
  RST / SOL          $<REDACTED>,533 -> $<REDACTED>
  CRCL / SOL         $   725,589 -> $     0
  BYD / SOL          $   442,122 -> $     0
  ROCKSTAR / SOL     $   418,458 -> $     0
```

**31% of re-polled pools lost more than 80% of peak liquidity inside 42
hours.** That is the base rate this branch is working against, and it is the
first real number this dataset has produced.

Third sampling/measurement error in this project caught by looking at the
data rather than the analysis: the clock artifact (research/22-adversarial-adjudication.md), the top-by-volume
survivorship frame (§34.8), and now absence-vs-collapse. The pattern is
consistent — the analysis was fine each time; the thing being counted was wrong.

## 34.11 PRE-REGISTERED: unicode name spoofing as a rug predictor

Noticed while fixing the above, so it is an observation, not a test.

Four pools carried **U+202E RIGHT-TO-LEFT OVERRIDE** in their names — a
character that reverses how the rest of the string renders, letting a token
display as something it is not:

```
‮RWA / SOL    peak $<REDACTED> -> $0
‮EFIL / SOL   peak $<REDACTED> -> $0
‮EFIL / SOL   peak $<REDACTED> -> $0
‮XGC / SOL    peak $<REDACTED> -> $0
```

**All four went to exactly $0**, against a 31.0% base rate. Under the null,
P(4/4) = 0.31^4 ≈ 0.009.

**This is not a finding and must not be treated as one.** n=4; the screen was
chosen after seeing the data; and it is one of several character classes I
could have flagged, so the multiple-comparison count is unrecorded and
greater than one. p≈0.009 on a post-hoc screen with n=4 is exactly the shape
of result this project has spent 3,440 trials learning to distrust.

So, pre-registered before further data arrives:

> **H1.** Pools whose name contains a bidi-control or zero-width character
> (`SPOOF_CHARS` in `crypto/collect.py`) collapse to <2% of peak liquidity at
> a higher rate than pools without.
>
> **Test.** Fisher exact, one-sided, on pools first observed AFTER
> 2026-08-30T15:30Z — today's four are excluded as the discovery sample.
> **Decision threshold:** p < 0.01 AND n ≥ 25 spoofed pools.
> **Stop rule:** if n ≥ 25 is not reached by 2026-10-01, report as
> underpowered and do not test.

The screen is cheap, deterministic, needs no model, and is already running.
That combination is rare enough to be worth the wait — and if it holds it is
a *risk filter*, not an edge: it says which pools to avoid, not which to buy.
Given §34.1's cost wall, avoidance is the only thing worth having here anyway.
