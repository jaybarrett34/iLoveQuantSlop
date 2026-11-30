# 2. Microstructure & Intraday Patterns — the effects with real support

These are the empirically robust regularities. Note what they have in common:
**almost all of them are about volatility, volume, liquidity or flow — not
about the direction of the next price move.**

## 2.1 Intraday seasonality (very high confidence)

The U-shape is one of the most replicated facts in market microstructure:
volume and volatility are elevated at the open and into the close, and sag at
midday. Sources: arXiv:1810.12099 (*Intraday Seasonalities and Nonstationarity of
Trading Volume*), arXiv:2111.02376 (*Multiplicative Component GARCH Model of
Intraday Volatility*), arXiv:2401.10722 (German bond futures stylized facts).

For a globally-traded product like MNQ/MES the shape is closer to a **W** — a
distinct hump at each major regional open, with the RTH open (08:30 CT) and the
close dominating.

**Practical consequence:** any model trained on raw 5-minute bars without
deseasonalising is largely learning the time of day. Two direct implications:

1. Normalise features by the time-of-day volatility profile before modelling.
2. Position sizing must be time-of-day aware — a fixed tick stop is a much tighter
   *risk-adjusted* stop at 08:35 CT than at 12:00 CT. This is a concrete,
   free improvement that requires no forecasting ability.

## 2.2 Overnight vs. RTH dynamics (high confidence)

Overnight and intraday returns have distinct statistical character; the open
re-prices accumulated overnight information (arXiv:1509.08079 on cross-correlation
asymmetry between intraday and overnight volatility). Gap behaviour and the
opening range are therefore structurally different regimes, and should be modelled
with separate parameters rather than pooled.

## 2.3 Order flow imbalance (high confidence, very short horizon)

*Returns and Order Flow Imbalances: Intraday Dynamics and Macroeconomic News
Effects* (arXiv:2508.06788) is directly relevant — it studies the **S&P 500 E-mini
futures** market with a structural VAR at **one-second** frequency, per 15-minute
bucket.

Findings:
- Price impact and flow impact are both significant at the one-second horizon.
- **Shocks dissipate almost entirely within a second.**
- Structural parameters vary strongly through the day with liquidity and spreads.
- Around scheduled macro news: price impact **rises**, flow impact **falls**,
  return volatility spikes, flow volatility falls.

Cross-impact work (arXiv:2112.13213) finds lagged cross-asset OFI improves intraday
return forecasts up to several minutes, **decaying rapidly**.

**Practical consequence — and a hard honesty point:** OFI is real but it lives at
sub-second to low-minutes horizons. Capturing it requires infrastructure Topstep
explicitly prohibits (HFT is banned; VPNs are banned outright; and API activity must
originate from your personal device, which rules out co-located or cloud execution —
see `05` §5.5 for the precise scope of the VPS claim, which I verified only for API
use rather than as a blanket Terms-of-Use rule). **OFI is therefore useful to you as a *filter*, not as
a signal** — e.g. "do not initiate into hostile flow" — rather than as an alpha source.

## 2.4 Scheduled news events (high confidence)

Volatility and price impact regime-shift around scheduled releases. This is the
best-supported *timing* effect available, and it is fully knowable in advance from
an economic calendar — no prediction required.

Topstep additionally **prohibits** deliberately trading max position size into a
scheduled major news event. So the rule and the research agree: **flatten or
de-size into the calendar.** This is a free, rule-compliant risk reduction.

## 2.5 Volatility and volume forecasting (high confidence — the positive results)

This is where machine learning genuinely works:

- **HAR** (Heterogeneous Autoregressive) remains a remarkably strong baseline for
  realized volatility and is hard to beat decisively.
- **HARNet** (arXiv:2205.07719) — CNN over HAR structure.
- **DeepVol** (arXiv:2210.04797) — dilated causal convolutions on high-frequency
  data; outperforms classical methods.
- Intraday **volume** forecasting with ML + high-frequency predictors
  (arXiv:2505.08180) — works, and matters for execution and liquidity timing.
- arXiv:2202.08962 — volatility forecasting exploiting *intraday commonality*.

Caveat worth keeping: several of these show deep learning beating HAR by margins
that are **statistically modest**, and HAR still wins on some loss functions
(notably QLIKE). Do not over-invest in architecture here — a well-specified HAR
captures most of the available skill at a fraction of the complexity and
overfitting risk.

**Practical consequence:** you can forecast *how much the market will move* far
better than *which way*. That maps directly onto stop placement, position sizing,
and trade-or-stand-aside decisions — which, per `05`, is exactly where the Topstep
constraint binds.

## 2.6 Opening range breakout / time-of-day momentum (moderate → low confidence)

Widely traded, weakly documented in peer review relative to its retail popularity.
The honest position: the *volatility* justification for the opening range is solid
(§2.1); the *directional* edge claimed for breakouts is much weaker and is exactly
the kind of effect the MNQ study (arXiv:2605.17724) failed to find. If you trade it,
treat it as a **volatility-harvesting structure with a time-based filter**, and
validate it under the protocol in `04` — do not assume it works because it is popular.
