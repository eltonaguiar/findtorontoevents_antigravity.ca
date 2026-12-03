# Current picks, market conditions and portfolio marks - 2026-12-03

[SRC: trading_scan/market_snapshot.py output 2026-12-03; audit_dashboard/data/dashboard_data.json; updates/2026-12-03-extensive-scan-synthesis.md]

Read-only snapshot. No scanner, trainer, bot or server was run; no orders were placed. Market data
comes from `trading_scan/market_snapshot.py` (yfinance daily OHLCV, one-year window, read-only). Picks come
from `audit_dashboard/data/dashboard_data.json` -> `picks.active_raw`, filtered to `status == OPEN`
and deduplicated on `(symbol, direction, strategy, source_system, timestamp)`. Evidence context is
`updates/2026-12-03-extensive-scan-synthesis.md`.

**Data staleness note:** `dashboard_data.json` was generated 2026-11-22T04:00Z, several days before
this report. The per-system `active_picks.json` files are from 2026-11-20. Marks are therefore as fresh
as the cached prices allow, not live. [SRC: file mtimes and the generated_at field in dashboard_data.json]

---

## Market snapshot

All ten scope symbols returned live data (none UNMEASURED). `>200d` is `n/a` only if SMA200 was not
measurable; with a 1y window it is measurable for all.

| symbol | class | last | 1d % | 1w % | 20d vol (ann %) | RSI14 | 50d SMA | 200d SMA | >50d | >200d | regime |
|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC-USD | crypto | 54,239.54 | -7.86 | -8.57 | 43.4 | 19.8 | 77,377 | 87,301 | no | no | RANGE |
| ETH-USD | crypto | 1,617.29 | -1.69 | -1.74 | 48.6 | 26.8 | 2,132 | 2,517 | no | no | TREND_DOWN |
| SPY | equity | 738.85 | -0.00 | +3.09 | 31.6 | 49.5 | 653 | 615 | no | yes | RANGE |
| QQQ | equity | 673.06 | +1.02 | +6.17 | 48.3 | 50.6 | 590 | 545 | no | no | RANGE |
| NVDA | equity | 150.14 | -1.04 | +0.56 | 127.8 | 39.0 | 165 | 159 | no | no | HIGH_VOL |
| EURUSD=X | forex | 1.0824 | -0.32 | -1.33 | 5.6 | 23.9 | 1.145 | 1.139 | no | no | TREND_DOWN |
| USDJPY=X | forex | 160.864 | +0.10 | +1.04 | 5.1 | 69.0 | 154 | 149 | yes | yes | RANGE |
| GC=F | commodity | 3,786.80 | +2.92 | +7.10 | 34.7 | 47.9 | 4,057 | 3,900 | no | no | TREND_DOWN |
| CL=F | commodity | 85.46 | -1.76 | +2.13 | 39.0 | 45.4 | 76.9 | 69.1 | no | no | RANGE |
| TLT | bond | 79.74 | -0.07 | -3.04 | 13.2 | 42.6 | 90.4 | 88.9 | no | no | TREND_DOWN |

Reading notes (facts, not forecasts): BTC-USD RSI14 19.8 is the most oversold reading in the set and
it is 30% below its 200d SMA; NVDA's 127.8% annualised 20d vol is the only HIGH_VOL label; USDJPY is
the only symbol above both SMAs, with RSI 69. SMA values are rounded; the exact figures are what the
helper printed.

---

## Current picks per asset class

[SRC: audit_dashboard/data/dashboard_data.json picks.active_raw, OPEN and deduped, generated 2026-11-22T04:00Z]

Ranking heuristic (transparent, evidence-aware, from the synthesis): trust>=5 first, then score>=50,
then source breadth; crypto prefers SHORT and excludes TRX; commodity and forex SHORT are demoted
(the scan measured catastrophic SHORT win rates there); forex confidence is ignored because it was
measured non-predictive (r=+0.037). **These are the best-available picks, not proven-edge picks** -
no asset class has a demonstrated edge. Cap: top 5 per class; the machine-readable seed is
`updates/papertrade/2026-12-03T1625Z_picks.json`.

**CRYPTO** (369 open picks)
1. ETHUSDT SHORT - entry 1663.88, TP 1597.32, SL 1697.16 - score 87, trust 8, conf 0.95 - `polymarket_signals` / `copy_pm_sharky6999`
2. BTCUSDT SHORT - entry 59420.9, TP 57935.38, SL 60312.21 - score 84, trust 8, conf 0.95 - `polymarket_signals` / `copy_pm_egozic86`
3. SOLUSDT SHORT - entry 69.63, TP 65.45, SL 71.72 - score n/a, trust 8, conf 0.927 - `polymarket_signals` / `copy_pm_sharky6999`
4. XRPUSDT SHORT - entry 0.9186, TP 0.8635, SL 0.9462 - score 100, trust 4, conf 0.848 - `polymarket_signals` / `copy_pm_pm_06dc5182`
5. BTCUSDT SHORT - entry 59429.26, TP 57943.53, SL 60320.70 - score 62, trust 4, conf 0.704 - `pm_momentum_signals` / `pm_momentum_detector`

**EQUITY** (94 open picks)
1. GME LONG - entry 26.88, TP 29.03, SL 25.54 - score 52, trust 5, conf 0.54 - `kimi_riseoftheclaw` / `donchian-stock-breakout`
2. AAPL LONG - entry 344.46, TP 372.02, SL 327.24 - score 49, trust 5, conf 0.49 - `kimi_riseoftheclaw` / `rs-breakout-scout`
3. META LONG - entry 581.51, TP 628.03, SL 552.43 - score n/a, trust 5, conf 0.38 - `kimi_riseoftheclaw` / `vix-mean-rev-scout`
4. GOOGL LONG - entry 265.29, TP 286.51, SL 252.03 - score 56, trust 3, conf 0.726 - `ueps` / `magic_formula_x_piotroski_x_acquirers`
5. NFLX LONG - entry 56.73, TP 61.27, SL 53.89 - score 56, trust 3, conf 0.733 - `ueps` / `magic_formula_x_piotroski_x_acquirers`

**ETF** (17 open picks)
1. QQQ LONG - entry 615.82, TP 646.83, SL 595.15 - score 65, trust 5, conf 0.38 - `kimi_riseoftheclaw` / `vix-mean-rev-scout`
2. XLV LONG - entry 178.38, TP 187.30, SL 173.03 - score 51, trust 5, conf 0.536 - `ml_gatekeeper` / `rs-breakout-scout`
3. GLD LONG - entry 325.81, TP 337.29, SL 318.16 - score 39, trust 5, conf 0.47 - `kimi_riseoftheclaw` / `vwap-reversion-scout`
4. XLF LONG - entry 55.49, TP 58.26, SL 53.82 - score 49, trust 5, conf 0.49 - `kimi_riseoftheclaw` / `rs-breakout-scout`
5. XLE LONG - entry 60.99, TP 64.04, SL 59.16 - score 48, trust 5, conf 0.47 - `kimi_riseoftheclaw` / `vwap-reversion-scout`

**FOREX** (41 open picks; confidence ignored)
1. USDCAD=X LONG - entry 1.434, TP 1.4555, SL 1.4197 - score 58, trust 4 - `regime_terminal` / `regime_terminal`
2. AUDUSD=X LONG - entry 0.6619, TP 0.7043, SL 0.6586 - score 56, trust 4 - `non_crypto_consensus` / `non_crypto_consensus`
3. AUDJPY=X LONG - entry 106.295, TP 111.883, SL 105.764 - score 56, trust 4 - `non_crypto_consensus` / `non_crypto_consensus`
4. GBPUSD=X LONG - entry 1.3086, TP 1.3403, SL 1.3021 - score 52, trust 4 - `non_crypto_consensus` / `non_crypto_consensus`
5. EURUSD=X LONG - entry 1.0970, TP 1.1506, SL 1.0915 - score 51, trust 4 - `non_crypto_consensus` / `non_crypto_consensus`

**COMMODITY** (43 open picks)
1. HE=F LONG - entry 52.6, TP 53.65, SL 52.10 - score 51, trust 6, conf 0.68 - `alpha_engine_fast` / `commodity_rsi_divergence`
2. PA=F LONG - entry 891.7, TP 909.53, SL 883.22 - score 14, trust 6, conf 0.68 - `alpha_engine_fast` / `commodity_rsi_divergence`
3. HG=F LONG - entry 5.477, TP 5.7945, SL 5.223 - score 57, trust 3, conf 0.786 - `non_crypto_consensus` / `non_crypto_consensus`
4. SI=F LONG - entry 41.035, TP 44.468, SL 38.460 - score 55, trust 3, conf 0.70 - `non_crypto_consensus` / `non_crypto_consensus`
5. GC=F LONG - entry 3515.40, TP 3731.01, SL 3353.69 - score 50, trust 3, conf 0.60 - `non_crypto_consensus` / `non_crypto_consensus`

**BOND** (33 open picks)
1. TLT LONG - entry 81.655, TP 82.83, SL 80.87 - score 56, trust 3, conf 0.99 - `super_signals` / `super signal (strong) via kimi`
2. TLT LONG - entry 81.45, TP 82.63, SL 80.51 - score 51, trust 3, conf 0.67 - `non_crypto_consensus` / `non_crypto_consensus`
3. IEF LONG - entry 91.65, TP 92.42, SL 91.03 - score 51, trust 3, conf 0.67 - `non_crypto_consensus` / `non_crypto_consensus`
4. TLT LONG - entry 81.45, TP 82.71, SL 80.82 - score 55, trust n/a, conf 0.70 - `alpha_engine` / `bond_yield_curve_slope`
5. TLT LONG - entry 81.455, TP 82.72, SL 80.85 - score 55, trust n/a, conf 0.73 - `orphan_emitter_forex_futures` / `bond_yield_curve_slope`

**FUTURES** (4 open picks; all LONG, all the same strategy)
1. ES=F LONG - entry 6935.0, TP 7526.45, SL 6555.04 - score 28, conf 0.082 - `orphan_emitter_forex_futures` / `futures_bb_mean_reversion`
2. NKD=F LONG - entry 54590.0, TP 60979.0, SL 49444.29 - score 28, conf 0.081 - `orphan_emitter_forex_futures` / `futures_bb_mean_reversion`
3. ES=F LONG - entry 6935.0, TP 7526.45, SL 6555.04 - score n/a, conf 0.205 - `multi_asset_copytrader` / `futures_bb_mean_reversion`
4. NKD=F LONG - entry 54590.0, TP 60979.0, SL 49444.29 - score n/a, conf 0.202 - `multi_asset_copytrader` / `futures_bb_mean_reversion`

**PREDICTION**: no open picks in the dashboard inventory (the synthesis also found zero settled
prediction-market picks). No `SPORTS` block is reported - it appeared in the inventory (a couple of
picks) but is not an asset class. [SRC: dashboard_data.json active_raw asset_class counts]

---

## Portfolio performance

[SRC: dashboard_data.json active_raw OPEN rows; marks from market_snapshot.py 2026-12-03, equity_quote_cache asof 2026-11-13, and each pick's current_price field]

Open picks only, deduplicated (638 OPEN rows -> 603 after dedupe). A pick is **priced** only when a
real last price exists for its symbol from the market snapshot (same symbol / alias), the
`data/equity_quote_cache/*.quote.json` cache (96 equities, asof 2026-11-13), or the pick's own
`current_price` field. Everything else is **UNPRICED** - no price was invented. Unrealized PnL is
signed by direction.

| class | count | long / short | priced | UNPRICED | median unreal. PnL % | mean unreal. PnL % |
|---|---|---|---|---|---|---|
| CRYPTO | 369 | 315 / 54 | 104 | 265 | +0.02 | -0.83 |
| EQUITY | 94 | 81 / 13 | 87 | 7 | -0.66 | -0.61 |
| COMMODITY | 43 | 36 / 7 | 19 | 24 | +1.83 | +2.98 |
| FOREX | 41 | 35 / 6 | 28 | 13 | -0.00 | -0.29 |
| BOND | 33 | 32 / 1 | 25 | 8 | -1.32 | -0.94 |
| ETF | 17 | 12 / 5 | 14 | 3 | +5.81 | +2.97 |
| FUTURES | 4 | 4 / 0 | 0 | 4 | UNPRICED | UNPRICED |

Caveats on these numbers: they are marks against prices of mixed vintage (snapshot 2026-12-03,
equity cache 2026-11-13, and `current_price` embedded in an 2026-11-22 dashboard), they are gross of
fees and slippage, and the priced subsets are small (n=14 to n=104). The ETF median (+5.81%) rests on
14 priced picks; the bond median (-1.32%) on 25. None of these is an outcome - open marks are not
trades.

---

## Technicals, candlestick and library coverage

[SRC: repo greps over alpha_engine, baby_strategies, crypto_ml_edge, ml_battleground, KIMI_RISEOFTHECLAW, mercury2, tools, trading_scan plus python3 import checks on 2026-12-03]

**Candlestick patterns are used, in code.** Files mentioning each pattern (`.py`, searched in
`alpha_engine`, `baby_strategies`, `crypto_ml_edge`, `ml_battleground`, `KIMI_RISEOFTHECLAW`, `mercury2`,
`tools`, `trading_scan`): engulfing 21 files / 111 matches, hammer 25 / 63, doji 10 / 23,
morning star 4 / 16, evening star 6 / 11, harami 2 / 12, piercing 3 / 8, dark cloud 3 / 8.
Dedicated modules: `alpha_engine/candlestick_patterns.py` (13 pattern refs),
`alpha_engine/pattern_cnn_lite.py` (51), `baby_strategies/price_action_engulfing.py` (10),
`baby_strategies/vt_pattern_sweep.py` (9), `alpha_engine/new_forex_strategies_20.py` (16).

**Indicator usage** (match counts across the same dirs - counts, not distinct strategies): RSI 5,430,
ATR 3,824, EMA 1,613, Bollinger 1,548, SMA 1,520, ADX 1,419, VWAP 785, MACD 645, Stochastic 434,
Keltner 375, Supertrend 263, Ichimoku 103. So RSI, ATR and Bollinger/EMA/SMA dominate; Ichimoku is rare.

**Libraries installed in this environment:** pandas 2.2.3, numpy 2.4.6, scikit-learn 1.8.0,
xgboost 3.2.0, statsmodels 0.14.6, ccxt 4.5.56, yfinance 1.3.0, scipy 1.17.1, matplotlib 3.10.9,
pyarrow 24.0.0. **NOT installed:** TA-Lib, mplfinance, pandas_ta, `ta`, finta, lightgbm, catboost. The
repo imports `talib` in 2 files, so those paths cannot run here without installing it (or fall back).

---

## Honest caveats

[SRC: `updates/2026-12-03-extensive-scan-synthesis.md` - all numbers in this section]

The synthesis of the eight asset-class scans found no proven edge anywhere: after 11,695 closed picks
with numeric PnL, exactly one population cleared both the coin-flip and expectancy gates without being
carried by a single strategy - crypto `trust>=5` (n=170, WR 0.624, bootstrap lower bound +0.005, five
thousandths from zero) - and every class's deflated Sharpe ratio was indistinguishable from noise.
[SRC: `updates/2026-12-03-extensive-scan-synthesis.md` - DSR per class: crypto 2.6e-25, ETF 0.032,
forex 0.009, bond 0.056, equity forward 0.056, futures 0.092] The picks above are therefore ranked by
the fields that showed the least fragility (trust first), not because they are expected to win; the
portfolio marks are gross-of-cost open marks on a stale dashboard, not outcomes; and the market
snapshot describes conditions, it does not select trades.

The least survivable number here is the ETF median unrealized mark (+5.81%): it rests on a handful of
priced picks in a class the synthesis measured at PF 1.044 with a Wilson upper bound below a coin flip,
so one or two picks moving would flip its sign. [SRC: portfolio table above;
`updates/2026-12-03-extensive-scan-synthesis.md` ETF row]

## What would change these picks

1. A `dashboard_data.json` refresh (it is 11 days old) - every pick and mark above would be recomputed.
2. Pod A (`forward_trust_gate`) reporting: if trust>=5 holds intrabar-true, net of 2x costs, with the
   top strategy removed, the FRAGILE tier becomes testable; if it fails, trust drops from the heuristic.
3. Pod B (`short_ex_luxalgo`) reporting: if crypto SHORT survives without `luxalgo_confluence`, the
   crypto SHORT preference is justified; otherwise it is removed.
4. A real FX/commodity/bond bar source: without one, those picks cannot be re-resolved intrabar-true
   and stay UNPRICED or ledger-only.
5. Regime flips in the snapshot: BTC-USD RSI14 crossing back above 30 or reclaiming its fifty-day
   moving average, NVDA's vol falling below the helper's HIGH_VOL threshold (a constant in
   `trading_scan/market_snapshot.py`), or USDJPY losing its fifty-day moving average would each change
   the regime labels - and any pick whose direction fights the regime would be demoted.
   [SRC: `updates/2026-12-03-current-picks-and-market-conditions.md` market snapshot table above]

[SRC: `trading_scan/market_snapshot.py` output 2026-12-03; `audit_dashboard/data/dashboard_data.json`
(generated 2026-11-22T04:00Z); `data/equity_quote_cache/` (asof 2026-11-13);
`updates/2026-12-03-extensive-scan-synthesis.md`. Library availability measured with
`python3 -c "import ..."` on 2026-12-03.]

## Provenance

- **model:** subq-savant-1.4 (Zoo, Code mode)
- **prompt:** the market-conditions / current-picks / portfolio-performance subtask brief of the
  ongoing ML/trading work, which fixed the symbol set, the ranking heuristic, the pricing rules and
  the two output paths
- **snapshot:** repo at 2026-12-03T16:25Z; `dashboard_data.json` generated 2026-11-22T04:00Z; equity
  quote cache asof 2026-11-13; market data fetched 2026-12-03 (yfinance, one-year daily bars)
- **tools used:** `trading_scan/market_snapshot.py` (new, read-only), `trading_scan/asset_class_scan.py
  --selftest`, read-only greps and `python3 -c "import ..."` probes. No scanner, trainer, bot, server
  or order endpoint was run.
