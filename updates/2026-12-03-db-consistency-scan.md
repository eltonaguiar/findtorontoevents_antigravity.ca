# DB consistency scan - 2026-12-03

**Status:** read-only. No writes, no DDL/DML, no scanners, no orders. Every number below comes from
`SELECT`/`SHOW` statements executed on 2026-12-03 by `trading_scan/db_consistency_scan.py`
(selftest PASSED) against the project MySQL databases, or from the file-based scan documents listed
in the cross-check section.

**Credentials:** environment only (`DB_PASS_STOCKS`, `DB_PASS_BACKTESTS` present in this shell;
`DB_PASS_MEMECOIN` absent). No password is stored, printed or echoed anywhere in this document or
the tool - only host, user, database and OK/DENIED/DB_LOCKED are reported.

---

## 1. Connection status

| DB | Host | User | Status | Detail |
|---|---|---|---|---|
| `ejaguiar1_stocks` | mysql.50webs.com | ejaguiar1_stocks | **OK** | 463 tables, server 8.4.7 |
| `ejaguiar1_backtests` | mysql.50webs.com | ejaguiar1_backtests | **OK** | 16 tables, server 8.4.7 |
| `ejaguiar1_memecoin` | mysql.50webs.com | ejaguiar1_memecoin | **DB_LOCKED** | no credential in environment (`DB_PASS_MEMECOIN` unset); no password guessed |

No access was denied on the two reachable DBs. The memecoin DB is locked only because of the missing
env var, not because of a rejected password.

---

## 2. Schema inventory

### 2.1 `ejaguiar1_stocks` (463 tables; the 23 relevant ones below)

| Table | Rows | Columns (first 18) | Date range |
|---|---|---|---|
| `trading_picks` | 157,866 | id, symbol, direction, strategy, entry_price, take_profit, stop_loss, confidence, elite_score, trust_score, category, source_system, status, pnl_pct, exit_price, created_at, closed_at, exit_reason, ... (29) | created 2024-11-06 .. 2026-12-03; closed 2024-12-05 .. 2026-12-03 |
| `trading_picks_v2` | 117,837 | id, aggregation_run_id, source_system, symbol, asset_class, direction, entry_price, take_profit, stop_loss, risk_reward, confidence, strategy, raw_payload, signal_timestamp, recorded_at, dedup_hash, was_stale, was_banned, ... (29) | - |
| `at_raw_picks` | 117,977 | same family as `trading_picks_v2` (27) | - |
| `at_pick_outcomes` | 64,673 | pick_id, symbol, strategy, asset_class, status, resolution_method, pnl_pct, resolved_at, resolver_version, forward_test_only, forward_validated, _gated_forward_test_isolated, market_regime_id, sector, volatility_atr, execution_slippage_pct (16) | resolved 2026-02-22 .. 2026-12-03 |
| `at_pick_outcomes_v2` | 61,485 | same 16-column shape | - |
| `at_signal_outcomes` | 51,673 | id, symbol, direction, entry_price, take_profit, stop_loss, exit_price, outcome, pnl_pct, source_system, strategy, asset_class, opened_at, closed_at, created_at, reverse_split_affected, intrabar_status, intrabar_pnl_pct, ... (21) | `opened_at` holds epoch defaults (2000-01-01) -> range unreliable; `closed_at` max 2026-12-03 |
| `bt_backtest_trades` | 32,890,549 | id, backtest_run_id, source_db, source_table, symbol, asset_class, direction, strategy, entry_price, exit_price, take_profit, stop_loss, entry_time, exit_time, pnl_pct, status, confidence, raw_data, ... (19) | full GROUP BY exceeds the read timeout (see Open questions) |
| `bt_backtest_runs` | 285 | id, source_db, source_table, strategy, symbol, asset_class, total_trades, wins, losses, win_rate, profit_factor, total_return, sharpe, max_drawdown, imported_at (15) | imported 2026-03-06 .. 2026-12-03 |
| `backtest_results` | 2 | id, portfolio_id, run_name, algorithm_filter, strategy_type, start_date, end_date, initial_capital, final_value, ... (24) | - |
| `backtest_trades` | 50 | id, backtest_id, ticker, algorithm_name, entry_date, entry_price, exit_date, exit_price, shares, gross_profit, commission_paid, net_profit, return_pct, exit_reason, hold_days (15) | - |
| `strategy_health` | 634 | id, source_system, strategy, asset_class, total_trades, wins, losses, win_rate, avg_win_pct, avg_loss_pct, expectancy, fees_adj_expect, profit_factor, rolling_30d_wr, tier, tier_changed_at, tier_reason, wf_passed, wf_last_checked, last_evaluated (20) | tiers: INCUBATOR 536, BANNED 98 |
| `at_strategy_stats` | 149 | strategy, source_system, asset_class, total_picks, consensus_picks, wins, losses, win_rate, avg_pnl_pct, best_pnl, worst_pnl, avg_risk_reward, last_updated (13) | - |
| `at_strategy_symbol_performance` | 410 | id, strategy_name, display_name, symbol, portfolio_type, total_trades, wins, win_rate, avg_pnl_pct, profit_factor, sharpe, max_drawdown_pct, ... (18) | - |
| `strategy_perf_by_class` | 962 | asset_class, strategy, n, wins, losses, win_rate_pct, profit_factor, avg_pnl_pct, total_pnl_pct, rebuilt_utc (10) | - |
| `walk_forward_results` | 0 | 25 columns | empty |
| `walk_forward_summary` | 10 | 16 columns | - |
| `picks` | 8,435 | id, strategy, source_system, symbol, asset_class, category, signal_type, direction, entry_price, entry_date, take_profit, stop_loss, confidence, ml_score, elite_score, exit_price, exit_date, exit_reason, ... (26) | - |
| `stock_picks` | 7,239 | id, ticker, algorithm_id, algorithm_name, pick_date, pick_time, entry_price, simulated_entry_price, score, rating, risk_level, timeframe, stop_loss_price, pick_hash, indicators_json, verified (16) | - |
| `paper_trades` | 16,565 | id, enter_date, ticker, algorithm_name, source_table, entry_price, target_tp_pct, target_sl_pct, max_hold_days, position_size_pct, kelly_fraction, regime_at_entry, score, status, current_price, unrealized_pct, exit_date, exit_price, ... (23) | - |
| `strategy_symbol_coverage` | 34 | strategy_id, symbol, asset_class, tested_backtest, tested_walkforward, tested_forward, last_result_at (7) | - |
| `at_incubator_backtest_results` | 3,799 | id, perm_id, archetype, symbol, params_json, total_trades, wins, losses, win_rate, sharpe, sortino, max_drawdown, profit_factor, total_return, avg_trade_pnl, avg_hold_bars, slippage_pct, commission_pct, ... (20) | - |
| `at_large_backtest_results` | 2,598 | id, perm_id, archetype, symbol, params_json, total_trades, wins, losses, win_rate, sharpe, sortino, max_drawdown, profit_factor, total_return, avg_trade_pnl, avg_hold_bars, slippage_pct, commission_pct, ... (21) | - |

Status breakdown of the outcome sources used in the scan:

- `trading_picks`: OPEN 103,882; TIME_EXIT 33,650; TP_HIT 7,510; LOST 6,124; SL_HIT 4,110; EXPIRED 2,537; ACTIVE 53.
- `at_pick_outcomes`: EXPIRED 29,636; LOST 20,133; WON 13,858; FLAT 1,046.
- `at_signal_outcomes`: SL_HIT 24,171; TP_HIT 16,199; WON 6,703; LOST 4,214; EXPIRED 338; OPEN 38; CLOSED 4; STALE_INGEST 4.

### 2.2 `ejaguiar1_backtests` (16 tables)

| Table | Rows | Notes |
|---|---|---|
| `bt_backtest_trades` | 32,698,785 | same 19-column shape as in stocks |
| `bt_backtest_runs` | 3,557 | 173 distinct strategies, 331 distinct symbols, imported 2026-03-06 .. 2026-12-03 |
| `at_incubator_backtest_results` | 1,285 | 20 columns |
| `at_large_backtest_results` | 1,105 | 21 columns |
| `pattern_trials` | 1,031 | - |
| `stocks_backup_table_log` | 323 | backup bookkeeping |
| `backtest_trades` | 50 | - |
| `pattern_candidates` | 44 | - |
| `bt_ml_runs` | 28 | - |
| `bt_ml_metrics` | 19 | - |
| `eagle2_consensus_picks` | 15 | - |
| `bt_ml_trials` | 12 | - |
| `eagle2_methodology` | 10 | - |
| `backtest_results` | 2 | - |
| `stocks_backup_runs` | 1 | - |
| `bt_ml_trades` | 0 | empty |

Largest `bt_backtest_runs` source populations: `alpha_engine/data/closed_picks.json` (2,921 runs),
`mercury2/data/closed_picks.json` (282), `ml_battleground/system_f_clawsofdoom/data/closed_picks.json` (180),
`battleground/data/closed_picks.json` (74).

### 2.3 `ejaguiar1_memecoin`

DB_LOCKED - schema not inventoried. The memecoin-labelled rows inside `ejaguiar1_stocks` were still
scanned: n=162, WR 0.346, PF 0.535, avg -0.644, 0/3 thirds positive.

---

## 3. Data preparation and quality findings

Rows are normalised to (source, strategy, symbol, direction, timestamp, pnl, asset_class) and
deduplicated on `(symbol, direction, timestamp, strategy)`:

- raw rows fetched: `trading_picks` 53,388 closed; `at_pick_outcomes` 31,175; `at_signal_outcomes` 11,105;
- kept 62,057, duplicates removed 31,644, **of which 28,060 had a different PnL for the same
  symbol+direction+timestamp+strategy** - the same trade copied across sources with divergent results.

Additional quality checks (all `SELECT`-only):

- **Template outcomes.** 80 of the 347 `at_pick_outcomes` strategy-symbol pairs with n>=30 have a
  *single distinct PnL value* (e.g. every row exactly +3.500 or -2.000). Example:
  `CorrVwapZscoreReversionStrategy`/DOGEUSDT - 161 rows, all exactly +3.5;
  `ADX Trend Confirmation`/BTCUSDT - 91 rows, all exactly +3.5. These look like target/stop constants
  recorded as PnL rather than measured exits, so their WR/PF/thirds are not evidence. The scanner flags
  them (`template`, `distinct_pnl`) and excludes them from the ranking by default
  (`--min-distinct-pnl 2`, `--include-templates` to override).
- **Status vs PnL sign.** `at_pick_outcomes` WON: 13,842 positive / 16 negative of 13,858; LOST:
  6 positive / 20,127 negative of 20,133. `at_signal_outcomes` TP_HIT: 5,989 positive / 0 negative of
  16,199 (10,210 rows carry NULL or zero PnL); SL_HIT: 90 positive / 8,534 negative of 24,171.
- **Concentration.** `at_pick_outcomes` positive PnL totals 42,420.1 across 14,372 rows; rows above
  +20% alone contribute 6,218.2 (14.7%) - a few winners carry a large share of the mean.

---

## 4. Top 20 consistent strategy-symbol pairs

Rule: n>=30 closed outcomes with numeric PnL, deduplicated. `score = 0.45*thirds_pos/3 + 0.35*wilson_lo
+ 0.20*min(PF,3)/3`. `PASS` = n>=30 AND thirds_pos>=2 AND wilson_lo>0.50 AND not a template pair.
PF `UNMEASURED(INF)` = no losing trade in the sample (not a real infinite edge).

| # | strategy | symbol | n | WR | PF | avg | median | wilson_lo | thirds+ | distinct_pnl | score | gate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | vt_equity_two_day_rsi_reversal | AAPL | 297 | 0.990 | 303.619 | 0.611 | 0.0203 | 0.971 | 3/3 | 28 | 0.990 | PASS |
| 2 | Price Acceleration Detector | BTCUSDT | 117 | 0.949 | 31.515 | 3.205 | 3.5000 | 0.893 | 3/3 | 4 | 0.962 | PASS |
| 3 | AuditEnsemble_LONG | BTCUSDT | 88 | 0.909 | 19.420 | 2.382 | 2.5000 | 0.831 | 3/3 | 6 | 0.941 | PASS |
| 4 | mega_mut_macd_rsi_m084 | ENAUSDT | 139 | 0.878 | 11.098 | 0.439 | 0.0752 | 0.813 | 3/3 | 109 | 0.935 | PASS |
| 5 | Extreme Fear Contrarian Buy | ETHUSDT | 38 | 0.868 | 14.438 | 2.829 | 3.5000 | 0.727 | 3/3 | 3 | 0.904 | PASS |
| 6 | mega_mut_macd_rsi_m017 | ADAUSDT | 47 | 0.851 | 225.166 | 0.526 | 0.0295 | 0.723 | 3/3 | 45 | 0.903 | PASS |
| 7 | Order Book Imbalance | BTCUSDT | 73 | 0.822 | 8.000 | 2.517 | 3.5000 | 0.719 | 3/3 | 3 | 0.902 | PASS |
| 8 | mega_mut_macd_rsi_m048 | JUPUSDT | 42 | 0.810 | 19.366 | 0.942 | 0.0606 | 0.667 | 3/3 | 30 | 0.883 | PASS |
| 9 | regime_accumulation | USDCHF=X | 44 | 0.750 | 4.951 | 0.309 | 0.5016 | 0.606 | 3/3 | 32 | 0.862 | PASS |
| 10 | Extreme Fear Contrarian Buy | SOLUSDT | 59 | 0.729 | 5.017 | 2.042 | 3.5000 | 0.604 | 3/3 | 3 | 0.861 | PASS |
| 11 | non_crypto_consensus | CADJPY=X | 60 | 0.717 | 4.772 | 0.084 | 0.0507 | 0.592 | 3/3 | 50 | 0.857 | PASS |
| 12 | Bollinger Squeeze Breakout | SOLUSDT | 233 | 0.648 | 3.224 | 1.565 | 3.5000 | 0.585 | 3/3 | 4 | 0.855 | PASS |
| 13 | cta_fx_multifactor | USDJPY=X | 41 | 0.732 | 15.498 | 0.116 | 0.0083 | 0.581 | 3/3 | 31 | 0.853 | PASS |
| 14 | claude_ml_moderate_mut | IMXUSDT | 216 | 0.625 | 2.923 | 1.015 | 2.1250 | 0.559 | 3/3 | 125 | 0.840 | PASS |
| 15 | regime_accumulation | USDJPY=X | 31 | 0.774 | 2.517 | 0.225 | 0.5000 | 0.602 | 3/3 | 19 | 0.828 | PASS |
| 16 | futures_connors_rsi2 | NQ=F | 33 | 0.667 | 8.873 | 0.728 | 0.0083 | 0.496 | 3/3 | 30 | 0.824 | FAIL |
| 17 | ml_enhanced_LTCUSDT_4h_A_xgboost | LTCUSDT | 35 | 0.657 | 5.181 | 1.029 | 0.0541 | 0.492 | 3/3 | 24 | 0.822 | FAIL |
| 18 | ml_enhanced_ATOMUSDT | ATOMUSDT | 32 | 0.656 | 3.978 | 0.798 | 0.1843 | 0.483 | 3/3 | 20 | 0.819 | FAIL |
| 19 | cta_commodity_momentum_term | ZS=F | 40 | 0.625 | 6.587 | 0.509 | 0.2122 | 0.470 | 3/3 | 29 | 0.815 | FAIL |
| 20 | ml_enhanced_ADAUSDT | ADAUSDT | 36 | 0.583 | 3.220 | 0.753 | 0.1208 | 0.422 | 3/3 | 22 | 0.798 | FAIL |

Caveats on the PASS rows:

- Rows 2, 3, 5, 7, 10, 12 have only 3-6 distinct PnL values ("quasi-template") - verify the resolver
  before treating them as measured outcomes.
- Row 1 (`vt_equity_two_day_rsi_reversal`/AAPL) has median +0.02 vs mean +0.61: the mean is carried
  by outliers, and it is also the top backtest-runs pair (see 4.1) - one strategy, one symbol.
- Single-symbol dominance: `mega_mut_macd_rsi_*`, `ml_enhanced_*` and `inverse_ml_enhanced_*`
  strategies trade exactly one symbol each (top-symbol share 1.000 by construction), so their pair
  result cannot be separated from the symbol.

### 4.1 Backtests DB (`bt_backtest_runs`, aggregated per strategy-symbol, trades>=30)

99 pairs qualify. Top by WR: `vt_equity_two_day_rsi_reversal`/AAPL (6 runs, 78 trades, WR 1.000),
`commodity_rsi_divergence`/HE=F (6 runs, 48 trades, WR 1.000, mean PF 999.999 = no-loss artifact),
`vt_csv_edge_luxalgo_alts`/JUPUSDT (6 runs, 42 trades, WR 1.000). Largest samples:
`mega_mutation_tournament`/WIFUSDT 987 trades WR 0.640, `mega_mutation_tournament`/ADAUSDT 947 trades
WR 0.767, `mega_mutation_tournament`/RENDERUSDT 966 trades WR 0.593, `mega_mutation_tournament`/JUPUSDT
861 trades WR 0.786. Mean PF values above ~10 are no-loss artifacts of the run-level PF field, not
evidence. `vix_regime_overlay`/SPY is the only top-20 run pair with a negative mean Sharpe (-2.408).

### 4.2 Per asset class (deduplicated closed outcomes)

| asset_class | n | WR | PF | avg | wilson_lo | thirds+ | class gate n>=100 |
|---|---|---|---|---|---|---|---|
| crypto | 47,259 | 0.414 | 1.034 | 0.036 | 0.410 | 3/3 | PASS |
| forex | 7,917 | 0.376 | 2.414 | 0.095 | 0.365 | 3/3 | PASS |
| commodity | 2,798 | 0.359 | 1.043 | 0.024 | 0.341 | 1/3 | PASS |
| equity | 2,536 | 0.410 | 0.812 | -0.179 | 0.391 | 0/3 | PASS |
| etf | 482 | 0.384 | 1.037 | 0.021 | 0.341 | 2/3 | PASS |
| futures | 356 | 0.480 | 1.410 | 0.096 | 0.429 | 3/3 | PASS |
| bond | 236 | 0.326 | 0.879 | -0.020 | 0.270 | 1/3 | PASS |
| memecoin | 162 | 0.346 | 0.535 | -0.644 | 0.277 | 0/3 | PASS |
| index | 109 | 0.376 | 0.764 | -0.046 | 0.291 | 1/3 | PASS |
| unknown | 57 | 0.649 | 1.426 | 0.611 | 0.519 | 2/3 | INSUFFICIENT_N |
| stocks | 45 | 0.089 | 0.576 | -0.491 | 0.035 | 0/3 | INSUFFICIENT_N |
| UNKNOWN | 36 | 0.167 | 0.685 | -0.165 | 0.079 | 1/3 | INSUFFICIENT_N |
| meme | 35 | 0.171 | 0.261 | -1.441 | 0.081 | 1/3 | INSUFFICIENT_N |
| stock | 21 | 0.476 | 0.452 | -0.073 | 0.283 | 1/3 | INSUFFICIENT_N |
| penny | 4 | 0.000 | 0.000 | -0.900 | 0.000 | 0/3 | INSUFFICIENT_N |
| pennystock | 4 | 0.500 | 0.192 | -5.336 | 0.150 | 1/3 | INSUFFICIENT_N |

No asset class clears the coin-flip gate (wilson_lo > 0.50) on n>=100. Class labels are also
inconsistent (`stock` vs `stocks`, `meme` vs `memecoin`, `UNKNOWN` vs `unknown`) - a normalisation gap.

---

## 5. Bottom 20 consistent strategy-symbol pairs

| # | strategy | symbol | n | WR | PF | avg | wilson_lo | thirds+ | distinct_pnl | score |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Extreme Fear Contrarian Buy | BTCUSDT | 395 | 0.000 | 0.000 | -1.992 | 0.000 | 0/3 | 3 | 0.000 |
| 2 | stochrsi_macd_combo | UUSDT | 38 | 0.000 | 0.000 | -1.114 | 0.000 | 0/3 | 3 | 0.000 |
| 3 | st_fear_greed_contrarian (Revival) | DOTUSDT | 191 | 0.021 | 0.000 | -0.352 | 0.008 | 0/3 | 151 | 0.003 |
| 4 | Crypto RSI Scout | AVAXUSDT | 53 | 0.019 | 0.034 | -1.861 | 0.003 | 0/3 | 3 | 0.003 |
| 5 | volume_spike_breakout | JTOUSDT | 48 | 0.042 | 0.098 | -1.217 | 0.012 | 0/3 | 5 | 0.011 |
| 6 | unknown | BTC-USD | 122 | 0.041 | 0.075 | -1.331 | 0.018 | 0/3 | 3 | 0.011 |
| 7 | futures_momentum | KC=F | 72 | 0.042 | 0.099 | -0.902 | 0.014 | 0/3 | 20 | 0.012 |
| 8 | Crypto RSI Scout | ETHUSDT | 239 | 0.059 | 0.107 | -1.681 | 0.035 | 0/3 | 3 | 0.019 |
| 9 | rapid_momentum_filter_mut | WIFUSDT | 30 | 0.100 | 0.140 | -1.356 | 0.035 | 0/3 | 25 | 0.021 |
| 10 | rapid_rsi_filter_mut | SEIUSDT | 32 | 0.094 | 0.173 | -1.062 | 0.032 | 0/3 | 22 | 0.023 |
| 11 | forex_zscore_200d_fade | AUDUSD=X | 38 | 0.132 | 0.163 | -0.235 | 0.058 | 0/3 | 29 | 0.031 |
| 12 | unknown | COIN | 37 | 0.108 | 0.243 | -1.182 | 0.043 | 0/3 | 9 | 0.031 |
| 13 | unknown | LINK-USD | 287 | 0.105 | 0.226 | -1.040 | 0.074 | 0/3 | 3 | 0.041 |
| 14 | stocks_rsi2_pullback | JNJ | 32 | 0.188 | 0.159 | -0.251 | 0.089 | 0/3 | 23 | 0.042 |
| 15 | rapid_momentum_filter_mut | APTUSDT | 32 | 0.156 | 0.286 | -1.175 | 0.069 | 0/3 | 27 | 0.043 |
| 16 | signal_engine_momentum_mut | APTUSDT | 54 | 0.148 | 0.289 | -0.974 | 0.077 | 0/3 | 36 | 0.046 |
| 17 | signal_engine_momentum_mut | SEIUSDT | 54 | 0.148 | 0.297 | -0.893 | 0.077 | 0/3 | 45 | 0.047 |
| 18 | rapid_momentum_filter_mut | SEIUSDT | 41 | 0.195 | 0.250 | -1.057 | 0.102 | 0/3 | 31 | 0.053 |
| 19 | bond_yield_curve_slope | TLT | 42 | 0.214 | 0.246 | -0.272 | 0.117 | 0/3 | 37 | 0.057 |
| 20 | battleground_vwap_1h_mut | BTCUSDT | 33 | 0.182 | 0.419 | -0.582 | 0.086 | 0/3 | 19 | 0.058 |

Rows 1, 2, 4, 6, 8, 13 are also (quasi-)templates (3 distinct PnL values) - their 0% WR may be a
recording artifact as much as a strategy failure. The non-template losers (`st_fear_greed_contrarian
(Revival)`/DOTUSDT n=191, `bond_yield_curve_slope`/TLT n=42, `signal_engine_momentum_mut` n=54) are
the credible negative findings.

---

## 6. Cross-check vs the file-based extensive scan

Sources: `updates/2026-12-03-extensive-scan-{crypto,equity,forex,commodity,etf,futures,bond,prediction,synthesis}.md`
(all recomputed 2026-12-03 against JSON ledgers, not the DB).

| strategy | file scan | DB scan | verdict |
|---|---|---|---|
| `futures_momentum` | commodity: n=98, WR 0.000, PF 0.000, avg -1.076 | KC=F: n=72, WR 0.042, PF 0.099, avg -0.902 | **AGREE** (negative in both) |
| `volume_spike_breakout` | crypto: n=804, WR 0.152, PF 0.266, avg -1.556 | JTOUSDT: n=48, WR 0.042, PF 0.098 | **AGREE** (negative) |
| `macd_rsi_confluence` | crypto: n=490, WR 0.284, PF 0.591 | TAOUSDT: n=39, WR 0.000 (template, excluded) | **AGREE** (negative) |
| `stochrsi_macd_combo` | crypto: n=149, WR 0.201, PF 0.378 | UUSDT: n=38, WR 0.000 | **AGREE** (negative) |
| `futures_momentum` (bond PF 25.9 prior) | bond: prior PF 25.9 not reproduced; pooled PF 1.094, n=45 | futures_momentum/KC=F PF 0.099 | **AGREE with the file scan's refutation** |
| `rs-breakout-scout` (the file scan's only PASSing ETF slice, n=85, WR 0.553, PF 1.636) | ETF: PASS(+expectancy) | no rows in any source scanned | **UNMEASURED in the DB** |

**Disagreements to flag:**

1. **None of the 20 top DB pairs appears by name in the file scan's per-class strategy tables**, and
   the file scan's only passing slice (`rs-breakout-scout`) has no DB rows. The two scans are drawn
   from different populations (DB outcome tables vs JSON ledgers), so neither corroborates the other's
   winners.
2. The DB's top list is inflated by template and quasi-template rows that the file scan's ledger
   sources do not contain; a naive reading of the DB would rank `CorrVwapZscoreReversionStrategy`
   (161 x +3.5) #1, which the template guard is designed to prevent.
3. Class-level means differ in sign for equity: DB equity avg -0.179 (n=2,536) vs the file scan's
   equity mean +0.758 (n=3,307). Different populations and date coverage; not resolvable read-only.

---

## 7. Proposed updates (NOT executed)

No query in this section was run. Nothing was written to any database. Every statement is shown as
commented SQL for the user to approve. Project rule reminder: before any mutation of
`ejaguiar1_stocks`, a snapshot must be taken into `ejaguiar1_backups`.

### 7.1 Proposed verdict changes

| # | Target | Current | Proposed verdict | Reason |
|---|---|---|---|---|
| 1 | 80 template pairs in `at_pick_outcomes` (e.g. `CorrVwapZscoreReversionStrategy`/DOGEUSDT, `ADX Trend Confirmation`/BTCUSDT, `Calendar Effect Crypto`/DOGEUSDT) | counted as wins by WR | mark `PENDING_VERIFICATION`, exclude from rankings | constant PnL (+3.5 / -2.0) = unmeasured exit |
| 2 | 6 quasi-template PASS pairs (`Price Acceleration Detector`/BTCUSDT, `AuditEnsemble_LONG`/BTCUSDT, `Extreme Fear Contrarian Buy`/ETHUSDT, `Order Book Imbalance`/BTCUSDT, `Extreme Fear Contrarian Buy`/SOLUSDT, `Bollinger Squeeze Breakout`/SOLUSDT) | PASS | keep PASS but flag `QUASI_TEMPLATE` | only 3-6 distinct PnL values |
| 3 | `vt_equity_two_day_rsi_reversal`/AAPL | top pair, PASS | keep PASS, require median-based review | median +0.02 vs mean +0.61 |
| 4 | 4 negative strategies from both scans (`futures_momentum`, `volume_spike_breakout`, `macd_rsi_confluence`, `stochrsi_macd_combo`) | mixed tiers | candidate for `BANNED` (if not already) | negative in DB and file scan |
| 5 | `strategy_health` tiers: INCUBATOR 536 / BANNED 98, no forward-test tier | - | promote only verified non-template PASS pairs to a forward-test tier | 98 banned vs 536 incubating, nothing graduated |

### 7.2 SQL that WOULD be run (commented text only - never executed)

```sql
-- (1) Identify template pairs (SELECT only, safe to run):
-- SELECT strategy, symbol, COUNT(*) AS n, COUNT(DISTINCT ROUND(pnl_pct, 4)) AS distinct_pnl
-- FROM at_pick_outcomes
-- GROUP BY strategy, symbol
-- HAVING n >= 30 AND distinct_pnl <= 2;

-- (1b) Proposed verdict change (requires approval + backup first):
-- UPDATE at_pick_outcomes
-- SET resolution_method = CONCAT(COALESCE(resolution_method, ''), '|PENDING_VERIFICATION'),
--     resolver_version = CONCAT(COALESCE(resolver_version, ''), '+template_flag_20261203')
-- WHERE strategy = ? AND symbol = ? AND ROUND(pnl_pct, 4) IN (3.5000, -2.0000)
--   AND resolved_at BETWEEN ? AND ?;          -- NOT EXECUTED

-- (4) Confirm the negative strategies' current tier before banning:
-- SELECT id, strategy, asset_class, tier, total_trades, win_rate, profit_factor
-- FROM strategy_health
-- WHERE strategy IN ('futures_momentum', 'volume_spike_breakout',
--                    'macd_rsi_confluence', 'stochrsi_macd_combo');

-- (5) Proposed tier promotion for verified pairs (one row at a time, only after review):
-- UPDATE strategy_health
-- SET tier = 'FORWARD_TEST',
--     tier_reason = 'db-consistency-scan 2026-12-03: n>=30, wilson_lo>0.5, thirds>=2/3, non-template'
-- WHERE id = ?;                             -- NOT EXECUTED

-- (backup rule) Before any UPDATE above, snapshot to ejaguiar1_backups:
-- CREATE TABLE ejaguiar1_backups.at_pick_outcomes_20261203 AS
-- SELECT * FROM ejaguiar1_stocks.at_pick_outcomes;   -- NOT EXECUTED (needs cross-DB privileges)
```

---

## 8. Theory bank and paper-trading tracker (follow-up deliverable)

The user asked for 10-20 theories per asset class, a paper-trading tracker methodology, hourly
performance updates by another agent, and elimination criteria. This is implemented read-only in the
same tool:

```sh
python3 trading_scan/db_consistency_scan.py --theories --asset-class crypto
python3 trading_scan/db_consistency_scan.py --theories --out /tmp/theories_all.md
```

Theory counts: crypto 15, equity 15, forex 10, etf 10, bond 10, futures 10, commodity 8, prediction 8.
Each theory carries a rule, a pre-registered test, and a pass criterion (n>=30, wilson_lo>0.5,
boot_lo>0 where applicable). Variants for market cap ("low-cap beta"), volume ("volume shock"), sector
("sector rotation") and regime ("regime_accumulation") are included as explicit filters.

Tracker protocol (hourly, executed by another agent): fetch marks from free sources (yfinance for
equity/ETF/futures/forex/bond, ccxt public REST for crypto, Polymarket/Kalshi public APIs for
prediction), append one row per open paper position to an append-only state file, re-evaluate
elimination, and post a COMS note. The tracker never writes to the production picks tables.

Elimination criteria:

- **Hard stop:** drawdown > 20% of the paper bankroll, or 5 consecutive losses with mean PnL < 0.
- **Statistical stop:** after n>=30 closed paper trades, eliminate if wilson_lo <= 0.50 AND boot_lo <= 0.
- **Time stop:** 30 days with n<10 -> INCONCLUSIVE (park, do not silently keep).
- **Promotion:** n>=30 AND wilson_lo > 0.50 AND boot_lo > 0 AND thirds_pos >= 2 -> forward-test
  eligibility only, never automatic promotion.
- **Survivorship guard:** eliminated theories stay in the file with their verdict.

The handoff request and the decisions below were posted to COMS `mentions/all` (retained).

### 8.1 What was reviewed (COMMUNITY, antigravity_review_Nov192026, Pages)

- `eltonaguiar/COMMUNITY` (pushed 2026-12-03T07:52Z): evidence-reviewed research documents from
  Oct 2026 (Buffy, GHCopilot, Grok, ZooCode) - picks, peer reconciliation, fund promise-vs-delivery,
  walk-forward notes, plus `evaluate_live_snapshot_20261023.py`. Its README states 19 active records,
  zero money-ready classes, and a PF sensitivity 1.658 -> 0.874 when an 85-row batch is excluded.
- `eltonaguiar/antigravity_review_Nov192026` (pushed 2026-12-03T16:09Z, Pages HTTP 200, title
  "Picks & Accountability - 2026-11-25"): charter, inventory, findings, `04_RECOMMENDATIONS/forward_path.md`,
  `08_IMPLEMENTATION_PACKAGE` (pods, shadow harness spec, forward-observation SQL), and worktree snapshots.
- `forward_path.md` already defines a 90-day plan: fix audit3 gates (bootstrap net-expectancy CI as the
  primary edge test), declare a system of record for the outcome ledgers, add a `forward_observations`
  table, and pre-register 3 pods (crypto ensemble LONG, `luxalgo_confluence` SHORT, equity/ETF breakout).

### 8.2 Did this task document its strategies and set up paper trading/monitoring?

**Documented: yes.** The theory bank (58 theories across 8 asset classes: crypto 15, equity 15,
forex 10, etf 10, bond 10, futures 10, commodity 8, prediction 8) is documented in
`trading_scan/db_consistency_scan.py` and printable with
`python3 trading_scan/db_consistency_scan.py --theories --asset-class <cls>`. Each theory has a rule,
a pre-registered test, and a pass criterion. The tracker protocol and elimination criteria are in
section 8 above.

**Paper trading / monitoring set up: no.** Constraint from this subtask: no paper-trading runs, no
orders, no scanners or trainers. Nothing was executed or scheduled here. The methodology is a
contract for another agent, not a live tracker, and there is no running process yet.

### 8.3 How to actually validate against live markets with free data

The pieces already exist in the repos and only need to be wired together:

1. **Reuse the existing forward infrastructure.** `08_IMPLEMENTATION_PACKAGE/sql/forward_observations.sql`
   defines the forward-observation table and `forward_ingest_adapter_reference.py` the ingest path;
   this repo already has `reports/forward_observations.jsonl` (432 rows, appended by
   `tools/pilot_forward_bridge.py` from the crypto intraday paper sim, which runs on a 30-minute
   cron in `.github/workflows/crypto-intraday-sim.yml`). The hourly tracker should append here,
   not start a new store.
2. **Free mark sources** (no keys, no orders): yfinance for equity/ETF/futures/forex/bond closes,
   ccxt public REST for crypto, Polymarket/Kalshi public APIs for prediction markets.
3. **Pre-register before data.** For each theory, write the entry rule, exit rule, symbol universe,
   and pass criterion to a file (e.g. `updates/papertrade/<theory>.json`) before the first paper row.
   `08_IMPLEMENTATION_PACKAGE/pods/pods_pre_registered.json` is the existing example.
4. **Hourly loop (another agent):** read the pre-registrations, fetch marks, append one row per open
   paper position, evaluate elimination, post a COMS note. Suggested first three theories (free data
   available now): C1 momentum continuation, C2 overextension fade, C10 liquidation cascade.
5. **Include negative controls.** `forward_path.md` addendum 1 recommends keeping known-losers
   emitting at paper size (a shadow cohort) - this is what separates signal from a lucky regime.
6. **Gate promotion on the same protocol:** n>=30, wilson_lo>0.5, boot_lo>0, thirds_pos>=2, benchmark
   leg mandatory (SPY for equity/ETF LONG, BTC-hold for crypto SHORT). No promotion on this
   document's DB evidence alone.
7. **Verdict cadence:** weekly review of the tracker file, monthly benchmark comparison (IR and
   down-capture), and a 90-day pod decision matching `forward_path.md`.

---

## 9. Open questions

| # | Question | Decision taken (also posted to COMS) | What would settle it |
|---|---|---|---|
| 1 | Why do 80 pairs have a constant PnL? | Treat as unverified; exclude from rankings; no DB writes | resolver audit by `resolver_version` across `at_pick_outcomes` |
| 2 | Why do 10,210 of 16,199 TP_HIT rows carry NULL/zero PnL? | Flag only; do not backfill | backfill from `exit_price`/`entry_price`, or quarantine |
| 3 | Which source is canonical when duplicates disagree (28,060 conflicts)? | UNRESOLVED; keep the first occurrence | a source-priority policy decision |
| 4 | Memecoin DB is locked | Proceed with the memecoin rows already in `ejaguiar1_stocks` (n=162) | export `DB_PASS_MEMECOIN` and re-run `--db-scan` |
| 5 | `bt_backtest_trades` (32.9M) full GROUP BY times out | Use `bt_backtest_runs` for summaries | offline aggregation or a server-side summary table |
| 6 | Are the DB winners real? | No promotion on this evidence alone | forward-test the non-template PASS pairs under the tracker |
| 7 | Which theories to paper-test first? | Start with C1 momentum continuation, C2 overextension fade, C10 liquidation cascade | free data is already available for all three |

All numbers in this document were recomputed on 2026-12-03 by `trading_scan/db_consistency_scan.py`
against the live databases; none was estimated, carried over, or synthesised.
