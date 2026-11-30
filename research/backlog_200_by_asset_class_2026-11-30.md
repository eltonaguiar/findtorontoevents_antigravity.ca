# 200 todos across asset classes — 2026-11-30

Scope note: "a set of 200 todos per asset class" is read as **200 todos total, allocated per asset class** (below). If 200 *each* is wanted, these decompose further rather than needing new ideas. Every item is tied to a pipeline that already exists in this repo, so each one is testable rather than aspirational.

Legend — `P0` = do this week, `P1` = next, `P2` = backlog.
Owner column is a *role*; dispatch is via COMS (`mentions/all`) since this session has no subagent tool.

---

## CRYPTO (45)

| # | Pri | Task | Verification |
|---|-----|------|--------------|
| C-01 | P0 | Re-run `ml_direction_honest/run.py` on `binance_4h_ext` (2020→2026) and publish fold-level symmetric net bps | artifact `direction_honest_*.json` with 6 folds incl. bear |
| C-02 | P0 | Score the short leg alone (`blocks_short_side`) for all 10 pairs; is short-side skill > cost? | `t_stat` on short leg |
| C-03 | P0 | Add deadband variants (P>0.55 short/long only vs 0.5) to measure turnover vs accuracy trade | same artifact, `turnover` field |
| C-04 | P0 | Replace isotonic P(up) threshold with a cost-aware threshold per pair (26–40bp) | threshold ≥ cost/expected move |
| C-05 | P1 | Extend 4h cache to 2019 for BTC/ETH/BNB/XRP/ADA/DOGE/LINK (pre-2020 regime variety) | `fetch_binance_4h_history.py --start 2019-01` |
| C-06 | P1 | Add a 2021-bull and 2025-range fold flag alongside the 2022-bear fold | fold flags in `splits.py` |
| C-07 | P1 | Vol-sizing model applied to the symmetric rule: does DD fall without killing expectancy? | `vol_sizing_latest.json` + combined run |
| C-08 | P1 | Test 1h timeframe with the same honest harness (data exists in MySQL `crypto_ohlcv`) | new artifact run |
| C-09 | P1 | Quantify funding-carry decay per year on our own funding CSVs (2021→2026) | yearly table, netted for 4 legs |
| C-10 | P1 | Net the funding-carry number for venue fees/transfers — the peer's 11.6%/yr is gross | netted annualized |
| C-11 | P2 | Cross-sectional (rank) crypto model instead of per-symbol time-series | IC of ranks |
| C-12 | P2 | Add open-interest and long-short ratio features (Binance futures metrics) | feature group ablation |
| C-13 | P2 | Add liquidation-cascade feature from public liquidation streams | ablation |
| C-14 | P2 | Basis (spot vs perp) term-structure features | ablation |
| C-15 | P2 | Stablecoin supply growth as a regime feature (on-chain) | ablation |
| C-16 | P2 | Exchange netflow features (Glassnode/Fred) — check licence before shipping | ablation |
| C-17 | P2 | Regime-conditional evaluation: does any feature work only in high-vol terciles? | tercile table |
| C-18 | P2 | Purged K-fold CV as a second opinion on the walk-forward (López de Prado) | CV vs WF agreement |
| C-19 | P2 | CPCV (combinatorial purged CV) distribution of Sharpe, not a single path | distribution plot |
| C-20 | P2 | Add PBO computed over the full config grid, not the proxy currently reported | `pbo.py` real implementation |
| C-21 | P2 | Triple-barrier label variants: 2:1 and 1:1 R:R, 12/48-bar max hold | label sensitivity table |
| C-22 | P2 | Label-noise audit: fraction of bars where barriers are touched by both TP and SL in the same bar | data-quality report |
| C-23 | P2 | Test whether the 3-class FLAT class is predictable at all (majority-class baseline gap) | balanced accuracy vs baseline |
| C-24 | P2 | Feature stability: PSI between train and test folds per feature | PSI table |
| C-25 | P2 | Drop features with |PSI| > 0.25 and re-run | A/B artifact |
| C-26 | P2 | Monotonic constraints on the vol regressor (higher ATR → higher predicted vol) | constraint test |
| C-27 | P2 | Calibration audit: reliability curve per fold (isotonic can overfit 20% val tail) | Brier raw vs cal per fold |
| C-28 | P2 | Replace isotonic with Platt scaling on the same val tail; compare Brier | A/B |
| C-29 | P2 | Per-pair cost map audit: is 40bp for ADA/DOGE/DOT/AVAX/LINK still current? | cost table refresh |
| C-30 | P2 | Slippage model by ADV bucket rather than fixed bps | cost sensitivity curve |
| C-31 | P2 | Position-size cap by liquidity (max % of 4h volume) | sizing rule |
| C-32 | P2 | Add a "no-trade" band around funding extremes (±0.1%/8h) | trade-count delta |
| C-33 | P2 | Test 4h bars built from 1h (aggregation honesty check) | bar-count diff |
| C-34 | P2 | Clock alignment audit: Binance 4h closes at 00/04/08/12/16/20 UTC — verify no shift | timestamp assert |
| C-35 | P2 | Survivorship: add delisted pairs (LUNA, FTT) and re-measure | universe manifest |
| C-36 | P2 | Stress window: May 2021, Nov 2022 (FTX), Aug 2024 — per-window expectancy | window table |
| C-37 | P2 | Fee-tier sensitivity: VIP0 vs VIP3 vs maker rebate | expectancy grid |
| C-38 | P2 | Latency assumption: signal at bar close, fill at next open +1 bar | A/B expectancy |
| C-39 | P2 | Test whether vol model improves *stop placement* (ATR multiples) rather than size | stop-hit rate |
| C-40 | P2 | Add a regime flip detector feed into sizing (repo has `regime_flip_detector.py`) | wiring test |
| C-41 | P2 | Batch the whole grid into one artifact with a single DSR over N trials | reproducibility script |
| C-42 | P2 | Reproduce results on a fresh checkout from the committed fetcher alone | clean-room run |
| C-43 | P2 | Write a one-page "why direction fails here" explainer for the audit site | docs page |
| C-44 | P2 | Convert the honest harness into a reusable package API (no CLI-only path) | import test |
| C-45 | P2 | Add CI job that runs the leakage tests only (fast) on every PR | workflow file |

## EQUITY (40)

| # | Pri | Task | Verification |
|---|-----|------|--------------|
| E-01 | P0 | Inventory which equity strategies in `alpha_engine/` have an honest (cost-aware, purged) harness | coverage list |
| E-02 | P0 | Apply the same block-trade + per-symbol compounding fix to any equity backtest that pools rows | diff of before/after |
| E-03 | P0 | Base-rate benchmark for equities: always-long hit rate per horizon (the 4h lesson) | base-rate table |
| E-04 | P1 | Survivorship audit of `data/cache/stock_long` — how many delisted tickers? | ticker list vs CRSP-like source |
| E-05 | P1 | Point-in-time fundamentals check: is `fundamentals_*` restated or as-reported? | provenance note |
| E-06 | P1 | Earnings-date embargo in the walk-forward (avoid trading through announcements) | fold config |
| E-07 | P1 | Intraday gap handling: open-to-close vs close-to-close labelling | label comparison |
| E-08 | P1 | Sector-neutral vs raw ranking test | IC comparison |
| E-09 | P1 | Run the vol-sizing model on equity indices (SPY/QQQ) | `vol_sizing` artifact |
| E-10 | P2 | Factor zoo replication: momentum, value, quality, low-vol on our panel | per-factor t-stats |
| E-11 | P2 | Multiple-testing correction across the factor zoo (BH + DSR) | corrected p-values |
| E-12 | P2 | Shorting cost model: borrow fees by market cap bucket | cost table |
| E-13 | P2 | Liquidity screen: median dollar volume > $5M | universe filter |
| E-14 | P2 | Split-adjusted vs unadjusted price audit (`stock_unadj` vs `stock_long`) | reconciliation |
| E-15 | P2 | Dividend/split event leakage check in features | event log |
| E-16 | P2 | Test 20/60/120-day rebalance cadences | expectancy grid |
| E-17 | P2 | Turnover-constrained optimisation (max 20%/month) | turnover report |
| E-18 | P2 | Regime split: rate-hike vs cut periods | per-regime table |
| E-19 | P2 | Add VIX term structure (already-fetched) as a regime feature | ablation |
| E-20 | P2 | Credit spreads (HY/IG) as risk-on/off input | ablation |
| E-21 | P2 | Test earnings-surprise drift with our `earnings_calendar_fetcher` data | event study |
| E-22 | P2 | Insider-transaction signal using `data/cache/insider` | event study |
| E-23 | P2 | Buyback announcement signal (EDGAR) — repo has `T212_EDGAR_AUDIT` | event study |
| E-24 | P2 | Accruals factor using `fundamentals_accruals` | IC |
| E-25 | P2 | Gross profitability factor using `fundamentals_gp` | IC |
| E-26 | P2 | Share-issuance factor using `fundamentals_shares` | IC |
| E-27 | P2 | Composite quality score with equal weights (no fitting) | IC vs fitted |
| E-28 | P2 | Compare equal-weight vs IC-weight composite out of sample | A/B |
| E-29 | P2 | Sector caps (max 25% per GICS sector) | exposure report |
| E-30 | P2 | Max single-name weight (5%) and effect on DD | DD comparison |
| E-31 | P2 | Benchmark choice audit: SPY vs equal-weight vs risk-free | excess-return table |
| E-32 | P2 | Deflated Sharpe for every published equity strategy | DSR column |
| E-33 | P2 | Flag any strategy with Sharpe > 2 and < 30 independent trades | red-flag list |
| E-34 | P2 | Weekend/overnight effect test (are we capturing close-only artefacts?) | session split |
| E-35 | P2 | Test whether ML beats the 12-1 momentum baseline net of costs | baseline gap |
| E-36 | P2 | Paper-trade the surviving equity configurations for 30 trading days | forward ledger |
| E-37 | P2 | Add delisting returns (−100%) to the backtest | result delta |
| E-38 | P2 | Universe reconstruction year by year (no future index membership) | membership audit |
| E-39 | P2 | Write a data-provenance table for every equity input file | `[SRC:]` markers |
| E-40 | P2 | Publish the equity null results to `research/NEGATIVE_RESULTS_FACTORS` | doc entry |

## COMMODITY (30)

| # | Pri | Task | Verification |
|---|-----|------|--------------|
| M-01 | P0 | Confirm which commodity series are real (futures vs ETF proxy) in `data/cache/futures` | provenance note |
| M-02 | P0 | Roll-method audit: are continuous contracts back-adjusted or ratio-adjusted? | contract spec |
| M-03 | P0 | Cost model for futures: commission + 1-2 ticks slippage per side | cost table |
| M-04 | P1 | Contango/backwardation (carry) factor on the full curve | IC |
| M-05 | P1 | CFTC COT positioning factor using `cftc_cot_fetcher` output | IC |
| M-06 | P1 | Seasonality test with 10-year minimum history per contract | per-month means |
| M-07 | P1 | Term-structure slope (front vs 6th month) factor | IC |
| M-08 | P1 | Vol-sizing on gold/oil with the new model | artifact |
| M-09 | P2 | Inventory surprises (EIA/USDA) — `usda_data_fetcher` exists | event study |
| M-10 | P2 | Weather-driven ag signals (NOAA) | event study |
| M-11 | P2 | Open interest change vs price divergence | IC |
| M-12 | P2 | Test whether carry survives transaction costs at monthly rebalance | net expectancy |
| M-13 | P2 | Cross-commodity momentum (12-month) | IC |
| M-14 | P2 | Sector momentum: energy vs metals vs ags | IC |
| M-15 | P2 | USD index conditioning (DXY) | conditional IC |
| M-16 | P2 | Real-rate conditioning for gold (TIPS yields) | conditional IC |
| M-17 | P2 | Storage-cost proxy for nat gas seasonality | feature spec |
| M-18 | P2 | Contract-liquidity screen (front-month volume) | universe filter |
| M-19 | P2 | Roll-yield harvest backtest net of costs | net expectancy |
| M-20 | P2 | Max-position limits by contract notional | sizing rule |
| M-21 | P2 | Margin/leverage stress test (2x, 5x) | DD table |
| M-22 | P2 | Test 1-day vs 5-day vs 20-day holding | expectancy grid |
| M-23 | P2 | Basis between ETF (GLD/USO) and futures | divergence table |
| M-24 | P2 | Handling of futures halts/limit moves in the backtest | rule doc |
| M-25 | P2 | Expiry-week effect | IC |
| M-26 | P2 | Curve inversion signal (front > 2nd) | IC |
| M-27 | P2 | Publish commodity nulls with the same standard as crypto | doc entry |
| M-28 | P2 | Cross-check against a public commodity momentum series | correlation |
| M-29 | P2 | Add commodity carry to the meta-portfolio allocator | wiring test |
| M-30 | P2 | One-page commodity verdict for the audit site | docs page |

## ETF (25)

| # | Pri | Task | Verification |
|---|-----|------|--------------|
| F-01 | P0 | Inventory `data/cache/etf_long` coverage and date range | manifest |
| F-02 | P0 | Expense-ratio drag included in ETF backtests | cost model |
| F-03 | P0 | Distribution (dividend) adjustment audit | reconciliation |
| F-04 | P1 | Sector-rotation backtest (XLK/XLE/XLF/... monthly) net of costs | expectancy |
| F-05 | P1 | Risk-parity across ETFs with the vol model | DD comparison |
| F-06 | P1 | Momentum-of-sectors (12-1) baseline | IC |
| F-07 | P2 | Flows data as a signal (ETF creations/redemptions) | IC |
| F-08 | P2 | Premium/discount to NAV for less-liquid ETFs | signal test |
| F-09 | P2 | Leveraged ETF decay quantification (TQQQ/SOXL) | decay table |
| F-10 | P2 | Inverse ETF cost/decay audit | decay table |
| F-11 | P2 | Correlation regime shifts across sectors | rolling corr |
| F-12 | P2 | Test equal-weight vs cap-weight benchmark choice | excess return |
| F-13 | P2 | Rebalance frequency sensitivity (M/Q/A) | grid |
| F-14 | P2 | Tax-aware holding-period constraint (LT vs ST) | turnover report |
| F-15 | P2 | Intraday execution assumption (close vs next open) | A/B |
| F-16 | P2 | Slippage by ETF ADV bucket | cost curve |
| F-17 | P2 | Cross-asset ETF momentum (bonds/gold/equities) | IC |
| F-18 | P2 | Vol-targeted SPY overlay with the new sizing model | artifact |
| F-19 | P2 | Drawdown-control overlay: de-risk at -10% | DD comparison |
| F-20 | P2 | Test the "sell in May" calendar effect properly | t-stat |
| F-21 | P2 | International ETF currency exposure adjustment | reconciliation |
| F-22 | P2 | Survivorship of closed ETFs | ticker list |
| F-23 | P2 | Publish ETF nulls | doc entry |
| F-24 | P2 | Wire ETF strategies into the forward ledger | ledger rows |
| F-25 | P2 | One-page ETF verdict | docs page |

## FOREX (35)

| # | Pri | Task | Verification |
|---|-----|------|--------------|
| X-01 | P0 | Verify `data/forex_rate_cache` frequency and whether it is mid or bid/ask | provenance |
| X-02 | P0 | Realistic spread model per pair (majors 0.5-1.5 pip, EM 5-20 pip) | cost table |
| X-03 | P0 | Swap/carry accrual per pair per day in the backtest | daily accrual field |
| X-04 | P1 | Carry-factor (rate differential) backtest net of both costs | net expectancy |
| X-05 | P1 | Momentum (1/3/12-month) baseline | IC |
| X-06 | P1 | Value (PPP deviation) baseline | IC |
| X-07 | P1 | Vol-sizing on FX (target vol per pair) | artifact |
| X-08 | P1 | Session-split evaluation (Tokyo/London/NY) | per-session table |
| X-09 | P2 | Central-bank calendar embargo | fold config |
| X-10 | P2 | NFP/CPI release windows excluded or flagged | event log |
| X-11 | P2 | Weekend gap risk modelling | gap distribution |
| X-12 | P2 | Broker-specific stop-hunt assumption audit | rule doc |
| X-13 | P2 | Correlated-pair exposure caps (EURUSD/GBPUSD) | exposure report |
| X-14 | P2 | USD-factor decomposition of returns | factor loadings |
| X-15 | P2 | Test carry+momentum combo vs each alone | A/B |
| X-16 | P2 | Cross-sectional FX ranking vs time-series | IC comparison |
| X-17 | P2 | Emerging-market liquidity screen | universe filter |
| X-18 | P2 | Pegged-currency exclusion (HKD, SAR) | universe filter |
| X-19 | P2 | Test 1h vs 4h vs daily signal horizons | grid |
| X-20 | P2 | Slippage sensitivity (0.5x, 1x, 2x spread) | expectancy curve |
| X-21 | P2 | Leverage/margin stress (10x, 30x) | DD table |
| X-22 | P2 | Rollover-cost sensitivity if holding through 5pm NY | cost delta |
| X-23 | P2 | Rate-differential data refresh from FRED | data freshness check |
| X-24 | P2 | MT4/MT5 statement reconciliation for any live FX | reconciliation |
| X-25 | P2 | Copy-trader signals (`copy_trader_intel`) evaluated with the same gates | gate report |
| X-26 | P2 | Myfxbook/ZuluTrade scraper data-quality audit | missingness report |
| X-27 | P2 | Survivorship of demo accounts in copy-trader data | account audit |
| X-28 | P2 | Per-broker spread distribution collection | dataset |
| X-29 | P2 | Test triangular-arb residuals (usually cost-dominated) | net expectancy |
| X-30 | P2 | Publish FX nulls | doc entry |
| X-31 | P2 | Forward-ledger FX pilot, 30 days | ledger rows |
| X-32 | P2 | One-page FX verdict | docs page |
| X-33 | P2 | Add FX to the gold/silver cross-check | correlation |
| X-34 | P2 | Currency-hedged vs unhedged comparison for equity sleeves | return delta |
| X-35 | P2 | Review `forex_carry_momentum_harvest.py` against these gates | audit note |

## BOND (25)

| # | Pri | Task | Verification |
|---|-----|------|--------------|
| B-01 | P0 | Inventory bond data actually in-repo (FRED series, TLT/IEF/SHY, `hml_daily`) | manifest |
| B-02 | P0 | Duration/curve exposure computation for any bond sleeve | factor loadings |
| B-03 | P0 | Cost model: bid/ask in 32nds, repo financing | cost table |
| B-04 | P1 | Curve steepener/flattener backtest (2s10s) net of costs | net expectancy |
| B-05 | P1 | Carry+roll-down return decomposition | attribution |
| B-06 | P1 | Credit-spread factor (HY/IG) — note FRED now limits HY to 3y | data limit doc |
| B-07 | P1 | Vol-sizing on TLT with the new model | artifact |
| B-08 | P2 | Duration-timed exposure vs constant duration | DD comparison |
| B-09 | P2 | Term-premium signal from NY Fed ACM data | IC |
| B-10 | P2 | Real-yield vs breakeven decomposition (TIPS) | attribution |
| B-11 | P2 | Fed-funds futures implied path as a feature | IC |
| B-12 | P2 | Auction-cycle effect (new issue cheapening) | event study |
| B-13 | P2 | Liquidity premium for off-the-run issues | signal test |
| B-14 | P2 | Month-end index rebalance effect | event study |
| B-15 | P2 | Convexity cost of long-duration in rate spikes | stress table |
| B-16 | P2 | 2022 rate-shock stress window | window table |
| B-17 | P2 | Test bond-equity correlation regime (2022 broke it) | rolling corr |
| B-18 | P2 | Repo/financing cost sensitivity for leveraged duration | cost delta |
| B-19 | P2 | Bond ETF premium/discount | signal test |
| B-20 | P2 | Municipal/credit alternative comparison | relative value |
| B-21 | P2 | Floating-rate vs fixed sleeve comparison | return delta |
| B-22 | P2 | Publish bond nulls | doc entry |
| B-23 | P2 | Wire bond carry into the meta-allocator | wiring test |
| B-24 | P2 | One-page bond verdict | docs page |
| B-25 | P2 | Data-gap audit for FRED series (revisions) | gap report |

---

## Cross-class (folded into the counts above; 10 highest-leverage items)

1. **C-01/C-02** — publish the symmetric, 6-fold, extended-history crypto result (this session).
2. **E-02** — the pooled-rows compounding bug may still exist in equity backtests.
3. **E-03/C-03** — every class needs a base-rate benchmark before any "hit rate" claim.
4. **C-20** — real PBO over the config grid, not the proxy.
5. **C-10** — the carry number everyone quotes is gross; net it.
6. **M-02/X-02/B-03** — cost and roll models are the binding constraint in every class.
7. **C-19** — CPCV Sharpe distribution instead of one walk-forward path.
8. **E-04/M-03** — survivorship and delisting bias audit.
9. **C-07/E-09/X-07/B-07/F-18** — one vol-sizing model, applied consistently across classes.
10. **All** — every result gets a `[SRC: ...]` provenance marker and a DSR column.

## Suggested dispatch (COMS `mentions/all`)

- **crypto-backtest owner**: C-01, C-02, C-03, C-05, C-07
- **equity owner**: E-02, E-03, E-04, E-05
- **multi-asset/cost owner**: M-02, M-03, X-02, B-03, C-29
- **stats owner**: C-20, C-21, C-19, E-32
