# What is actually predictable at high certainty (2026-11-30)

Asked: find something in equities/ETFs/bonds/commodities/futures/options with materially higher
certainty than the peer's table (hit 0.516–0.538, AUC 0.515–0.524, i.e. a coin flip).

**Answer: direction is not available at any horizon tested. Volatility is, at 81–84 %.**

Everything below is parameter-free (no fitting, no thresholds estimated from the sample),
measured on non-overlapping windows, with the predictor known at time *t* and the outcome measured
strictly after *t*.

## 1. Direction — refuted at 1 month, not just at 1 hour

The peer's result was 1h/1d. This adds the horizon where direction is supposed to work: 12-1
time-series momentum predicting the sign of the next 21 days, across **96 assets** (27 long-panel
crypto/FX/commodity series, 20 ETFs, 49 US equities):

| metric | value |
|---|---|
| median raw hit rate | 0.536 |
| median **base rate** of an up-month | **0.572** |
| **median edge over base rate** | **−0.036** |
| assets with raw hit > 55 % | 32 % |
| assets whose hit rate beats their own base rate | **few** (SPY 0.623 vs 0.636; QQQ 0.566 vs 0.644; VOO 0.648 vs 0.698) |

The 60 %+ hit rates on SPY/VOO/VTI are **just the equity risk premium** — a rising market is up
~60–70 % of months regardless of signal. Judged against the only honest baseline, the trend rule
is *worse* than always-long on hit rate, even though its long/short P&L is positive (+41 bp/month
median, which comes from avoiding down-months, not from guessing them correctly).

So: no directional predictor in this repo, at any horizon tested, beats its base rate. That
independently reproduces the peer's conclusion by a different route, and extends it.

## 2. Magnitude — the one thing that is genuinely high-certainty

Prediction: **"implied volatility will exceed the volatility actually realised over the next
month"**. Implied vol is known at the close; realised vol is measured over the following 21 days,
so there is no look-ahead and nothing is fitted.

| index | underlying | months | hit rate (21d) | hit rate (5d) | median premium |
|---|---|---|---|---|---|
| VIX | S&P 500 | 262 | **0.813** | 0.802 | +4.26 vol pts |
| VXN | Nasdaq 100 | 262 | **0.771** | 0.760 | +3.91 |
| GVZ | gold | 221 | **0.751** | 0.729 | +2.89 |
| OVX | crude oil | 233 | **0.712** | 0.764 | +5.14 |
| MOVE | US 10y rates | 258 | 0.550 | 0.624 | +1.39 |

Covering 2005-01 → 2026-10. It is **not universal**: in rates it is 55 %, i.e. essentially absent.

Stability: **82 % of years** had a VIX hit rate above 70 %. The failures are exactly the years you
would expect — 2022 (0.417), 2008 (0.500), 2018 (0.583).

By IV level, certainty barely moves (0.79–0.87 across quintiles), so this is not an artifact of
one volatility regime.

## 3. The refinement that matters — conditioning cuts the tail, not the hit rate

| bucket | months | hit rate | median premium | **worst single month** |
|---|---|---|---|---|
| all | 244 | 0.816 | +4.13 | −67.7 |
| contango (VIX < 3-month) | 220 | 0.818 | +4.13 | −67.7 |
| **20 ≤ VIX < 30** | **68** | **0.838** | **+6.07** | **−22.9** |
| VIX < 20 | 157 | 0.803 | +3.62 | **−67.7** |
| VIX ≥ 30 | 19 | 0.842 | +5.20 | −48.8 |

Same certainty everywhere; a **three-fold difference in the worst case**. The 81 % hit rate is
cheapest precisely where the disaster lives: selling vol at VIX < 20 is what produced −67.7
(February 2018, VIX 9 → 50). The 20–30 band keeps 83.8 % certainty and caps the observed worst
month at −22.9 vol points.

## 4. What it pays, honestly

Short-variance P&L on the S&P (variance units, monthly, 262 months, 10 vol points of collateral
per unit of vega, **gross of option costs and hedging slippage**):

| metric | value |
|---|---|
| months positive | **81.3 %** |
| Sharpe | **+0.32** |
| max drawdown | −10.1 % |
| worst months | 2020-03 (−54.5), 2008-10 (−48.4), 2008-11 (−30.2) |

**81 % certainty and a Sharpe of 0.32 are not in contradiction.** The losses are rare and enormous;
that is the entire economic content of a risk premium. Anyone quoting the hit rate without the
worst month is selling a story.

## 5. Why this is defensible rather than data-mined

- **Zero free parameters.** The rule is "is IV above subsequent RV" and "is 20 ≤ VIX < 30". Nothing
  was fitted, so there is no overfitting channel and no walk-forward needed to make the estimate
  unbiased — though the 21-year span covers 2008, 2018, 2020 and 2022 out of sample by construction.
- **The effect is one of the most replicated in finance** (Carr & Wu 2009; Bollerslev, Tauchen &
  Zhou 2009): index option implied variance sits above realised variance because investors pay for
  crash insurance. We are measuring a known premium, not discovering a pattern.
- **Its failure mode is documented and conditional, not mysterious**: it loses when volatility
  jumps, which is observable in the term structure and in the VIX level before the fact.
- **Non-overlapping samples** at every horizon (monthly steps for 21-day outcomes), so the hit
  rates are counts of near-independent events rather than the same 21 days counted 21 times.

## 6. What is NOT claimed

- Not a directional prediction. It says nothing about whether the market goes up.
- Not high Sharpe — 0.32, with −54 vol points in a single month.
- Not universal: 55 % in rates, 71 % in oil. Equity index is where it lives.
- **Not executable here.** There is no options chain, no VIX-futures data and no execution path in
  this repo; the P&L is a variance-swap proxy, gross of option costs. Any live use starts as paper.
- The hit rates were observed before this write-up existed, so this is **exploratory**, not a sealed
  confirmatory test. What makes it credible is that the rule has no parameters and the phenomenon
  is pre-existing in the literature — not that it was pre-registered.

## 7. Head-to-head with the peer's table

| predictor | horizon | certainty | baseline it must beat | verdict |
|---|---|---|---|---|
| peer: SPY/AAPL/MSFT direction | 1d | 0.505–0.538 | base rate 0.503–0.542 | coin flip |
| peer: BTC direction | 1h | 0.510 | base rate 0.501 | coin flip, net Sharpe −1.55 |
| **12-1 trend direction (96 assets)** | 21d | median 0.536 | **median base 0.572** | **worse than base rate** |
| **VIX > next-month RV** | 21d | **0.813** | n/a (no base-rate ambiguity: the event is the prediction) | **usable** |
| **VIX > next-month RV, 20≤VIX<30** | 21d | **0.838** | as above | **best available, worst month −22.9** |

## Files

- `tools/research/certainty_scan.py` — reproduces every number above (~90 s, needs network for
  Yahoo series).
- `research/CERTAINTY_SCAN_2026-11-30.json` — per-index hit rates, per-quintile breakdown, worst
  years, conditioning table, all 96 TSMOM assets.

## Limits

- VIX is a 30-day constant-maturity index, not a tradeable contract; the 21-day window is an
  approximation of its horizon.
- The P&L uses a declared collateral convention (10 vol points per unit of vega) that I chose, not
  one derived from a margin model.
- Option bid-ask and gamma-hedging costs are excluded; a real short-variance book pays them, and
  they are largest exactly in the states where the premium is richest.
- One market regime (post-2005, zero-rate-to-normal) — no pre-2005 data was pulled.
