# Strategy hub - TODOs by asset class

Generated 2026-12-04 from `docs/strategy_hub/strategies_hub.json` (built 2026-12-04T16:50:53.961397+00:00). Every number below is read from the hub; nothing is estimated. PAPER ONLY - no orders, no capital, not investment advice.

**Ladder** (`tools/strategy_hub.py`): ACCUMULATING -> CANDIDATE (n>=30, mean>0, t>=2) -> FORWARD (n>=100, mean>0, t>=2, pf>=1.2) -> PROVEN (n>=300, t>=3, pf>=1.3). A row is ELIMINATED when mean<=0 at n>=100 or its own falsifier fires. FORWARD/PROVEN are capped at CANDIDATE unless the evidence tier is PAPER_FORWARD or LIVE_PAPER.

**Priority** = proximity to the FORWARD gate: **HIGH** = the row already clears the gate numerically (only trade count or forward paperwork missing); **MEDIUM** = registered but never measured (OBSERVE), or blocked on a small feed (required_n<=50); **LOW** = far from the gate or blocked on an external feed; **FILTER** = a gate/safety row, not a strategy.

## CRYPTO

Rows: 34 - ACCUMULATING 7, BLOCKED_ON_DATA 5, CANDIDATE 9, ELIMINATED 6, OBSERVE 7. Open TODO items: 28.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| CR-05 | stablecoin_supply_expansion | CANDIDATE | 488 | 2.02 | 1.091 | 1.4 | All numeric FORWARD gates met (n=488, t=2.02, pf=1.4) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| CR-12 | alt_season_breadth | CANDIDATE | 600 | 3.07 | 3.439 | 1.86 | All numeric FORWARD gates met (n=600, t=3.07, pf=1.86) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| HERMES-N02 | sma50_trend_h20_2atr | CANDIDATE | 386 | 4.97 | 6.378 | 2.3 | All numeric FORWARD gates met (n=386, t=4.97, pf=2.3) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| R6_crypto_rp_mom_top3 | Crypto weekly top-3 risk-parity momentum | CANDIDATE | 803 | 3 | 1.571 | 1.57 | All numeric FORWARD gates met (n=803, t=3, pf=1.57) but capped: unstated evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| KYT-01 | keltner_up_h10 | CANDIDATE | 289 | 4.48 | 4.832 | 2.31 | All numeric FORWARD gates met (n=289, t=4.48, pf=2.31) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| KYT-02 | donchian20_h10 | CANDIDATE | 273 | 4.47 | 4.949 | 2.4 | All numeric FORWARD gates met (n=273, t=4.47, pf=2.4) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| KYT-03 | bb_break_up_h10 | CANDIDATE | 246 | 4.47 | 5.019 | 2.48 | All numeric FORWARD gates met (n=246, t=4.47, pf=2.48) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| KYT-04 | vol_break_h10 | CANDIDATE | 157 | 3.81 | 6.071 | 2.77 | All numeric FORWARD gates met (n=157, t=3.81, pf=2.77) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| CR-09 | memecoin_lead_lag | CANDIDATE | 147 | 2.68 | 2.357 | 1.98 | All numeric FORWARD gates met (n=147, t=2.68, pf=1.98) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| COP-EMA-CRYPTO | bracket_ema9_ema21_crypto | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-GAINER-CRYPTO | forward_relative_gainer_crypto | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-PATTERN-CRYPTO | bracket_breakout_engulfing_crypto | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-RSI-CRYPTO | bracket_rsi14_reversion_crypto | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| IH-01 | funding_rate_arb | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| IH-02 | pairs_trading | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| IH-05 | flash_crash_reversal | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| R18_crypto_monthly_rp_mom | Crypto monthly risk-parity momentum (BTC/ETH | ACCUMULATING | 213 | 1.44 | 6.681 | 2 | t>=2 (now t=1.44) | LOW |
| CR-06 | eta_squeeze_breakout | ACCUMULATING | 85 | 1.3 | 1.097 | 1.54 | 15 more closed trades to n=100; t>=2 (now t=1.3) | LOW |
| CR-04 | weekend_gap_fade | ACCUMULATING | 74 | 0.66 | 0.665 | 1.53 | 26 more closed trades to n=100; t>=2 (now t=0.66) | LOW |
| CR-07 | rsi2_extreme_above_200d | ACCUMULATING | 81 | 0.48 | 0.129 | 1.06 | 19 more closed trades to n=100; t>=2 (now t=0.48); pf>=1.2 (now pf=1.06) | LOW |
| CR-03 | btc_dominance_rotation | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs BTC dominance series + top-50 majors (declared source: yfinance) | LOW |
| CR-11 | exchange_netflow_negative | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs exchange netflow feed (declared source: yfinance) | LOW |
| CRYPTO_BB_BREAKOUT | Bollinger Band Breakout (Close > BB_upper, e | BLOCKED_ON_DATA | 10 | - | - | - | Needs: placeholder ledger: 10 identical trades, no variance to test (declared source: yfinance daily OHLC) | LOW |
| CRYPTO_MACD_CROSS | MACD Crossover (MACD > signal) | BLOCKED_ON_DATA | 10 | - | - | - | Needs: placeholder ledger: 10 identical trades, no variance to test (declared source: yfinance daily OHLC) | LOW |
| CR-10 | session_seasonality | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs hourly bars (2h hold) (declared source: yfinance) | LOW |
| CR-02 | liquidation_wick_reclaim | ACCUMULATING | 13 | 0.84 | 3.741 | 2.17 | n>=30 first (17 more); 87 more closed trades to n=100; t>=2 (now t=0.84) | LOW |
| CR-08 | basis_carry | ACCUMULATING | 21 | 0.28 | 0.446 | 1.2 | n>=30 first (9 more); 79 more closed trades to n=100; t>=2 (now t=0.28) | LOW |
| BH-BTC | buyhold_btc | ACCUMULATING | 12 | 1.52 | 165.451 | 11.62 | n>=30 first (18 more); 88 more closed trades to n=100; t>=2 (now t=1.52) | LOW |

Closed rows (no TODO):

- **CR-01** funding_extreme_fade - Killed by its own falsifier: mean net -1.461% <= 0 at n=109
- **T-CRYPTO-08** Session VWAP Deviation Reversion - Eliminated (out-of-sample split)
- **R3-MIMO** R3_btc_regime_gated_breakout - Killed by its own falsifier: t 0.43 < 2.00 at n=290
- **HERMES-05** rapid_momentum_filter_mut - Killed by its own falsifier: mean net -0.262% <= 0 at n=364
- **HERMES-06** luxalgo_confluence - Killed by its own falsifier: mean net -0.015% <= 0 at n=439
- **HERMES-07** claude_ml_moderate_mut - Killed by its own falsifier: t 0.29 < 2.00 at n=160

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#15** - Half-split declines: CR-09 (2.40 -> 1.12), CR-05 (1.72 -> 1.09), R18_crypto_monthly_rp_mom (1.14 -> 1.05); KYT-02/03/04 all have last-quarter t < 1.
- **#7** - KYT-01 verified against its own trades: CONFIRMED (n=289, mean 4.8319, clustered t 4.478, PF 2.314), OOS half cluster t 1.98.
- **#34** - Cluster-integrity sweep: R18_crypto_monthly_rp_mom's displayed t 2.14 is the iid number - the correct clustered t is 1.440, so it should be ACCUMULATING, not CANDIDATE. R6's t 4.19 corrects to 2.996, R2's 4.92 to 2.203 (17 clusters for 102 trades, deff 6.0).
- **#35** - Survivor ranking: R18 has the WORST last-12m mean in the hub (-10.35%), and no row with fresh data (<=90 days) has 12m mean>0 with t>=2.
- **#38** - The entry_utc clustering fix is landed (tools/strategy_hub.py + tests); the hub now stores R6 319 clusters, R18 76, R2 17, R13 34, and R18 re-laddered to ACCUMULATING.
- **#43** - Forward-test queue: CR-05, CR-09, KYT-04 are WATCH; KYT-02, KYT-03, R6_crypto_rp_mom_top3, CR-12, HERMES-N05 are DO-NOT-FORWARD; KYT-01 is the weakest READY (12m t -0.77).

## EQUITY

Rows: 32 - ACCUMULATING 7, BLOCKED_ON_DATA 7, CANDIDATE 10, ELIMINATED 2, OBSERVE 5, RETIRED 1. Open TODO items: 29.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| EQ-07 | vix_term_structure | CANDIDATE | 56 | 2.08 | 2.008 | 2.16 | 44 more trades to n=100 | HIGH |
| EQ-05 | sector_relative_strength | CANDIDATE | 405 | 3.76 | 0.979 | 1.65 | All numeric FORWARD gates met (n=405, t=3.76, pf=1.65) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| EQ-08 | turn_of_month | CANDIDATE | 406 | 2.37 | 0.302 | 1.38 | All numeric FORWARD gates met (n=406, t=2.37, pf=1.38) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| EQ-09 | low_vol_anomaly | CANDIDATE | 406 | 3.95 | 1.441 | 1.71 | All numeric FORWARD gates met (n=406, t=3.95, pf=1.71) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| HERMES-N01 | vol_squeeze_trend | CANDIDATE | 841 | 5.4 | 1.888 | 1.77 | All numeric FORWARD gates met (n=841, t=5.4, pf=1.77) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| HERMES-N07 | turn_of_month_long_spy | CANDIDATE | 407 | 3.53 | 0.314 | 1.53 | All numeric FORWARD gates met (n=407, t=3.53, pf=1.53) but capped: unstated evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| S1-MIMO | S1_mega_rsi30_20d | CANDIDATE | 246 | 3.82 | 2.567 | 2.15 | All numeric FORWARD gates met (n=246, t=3.82, pf=2.15) but capped: unstated evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| EQ-04 | 52w_high_breakout | CANDIDATE | 218 | 2.66 | 1.395 | 1.58 | All numeric FORWARD gates met (n=218, t=2.66, pf=1.58) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| HERMES-N09 | vix_collapse_long_spy_h10 | CANDIDATE | 141 | 2.09 | 0.527 | 1.63 | All numeric FORWARD gates met (n=141, t=2.09, pf=1.63) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| R2_best_six_months | Best-six-months seasonality (Nov-Apr, US equ | CANDIDATE | 102 | 2.2 | 5.367 | 3.36 | All numeric FORWARD gates met (n=102, t=2.2, pf=3.36) but capped: unstated evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| EQ-12 | buyback_announcement_drift | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs buyback announcement data (declared source: yfinance) | MEDIUM |
| COP-EMA-EQUITY | bracket_ema9_ema21_equity | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-GAINER-EQUITY | forward_relative_gainer_equity | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-PATTERN-EQUITY | bracket_breakout_engulfing_equity | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| IH-03 | betting_against_beta | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| IH-04 | quality_minus_junk | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| LAB-EQUITY-SPY200 | eq_spy_200d_trend | ACCUMULATING | 30 | 1.48 | 2.69 | 3.26 | 70 more closed trades to n=100; t>=2 (now t=1.48) | LOW |
| HERMES-N08 | late_sept_slump_short_h10_stop35 | ACCUMULATING | 36 | 1.22 | 0.647 | 1.81 | 64 more closed trades to n=100; t>=2 (now t=1.22) | LOW |
| COP-RSI-EQUITY | bracket_rsi14_reversion_equity | ACCUMULATING | 76 | 0.92 | 1.066 | 1.49 | 24 more closed trades to n=100; t>=2 (now t=0.92) | LOW |
| EQ-06 | breadth_thrust | ACCUMULATING | 248 | 0.89 | 0.26 | 1.16 | t>=2 (now t=0.89); pf>=1.2 (now pf=1.16) | LOW |
| EQ-11 | opex_pin | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs option open interest / max-pain strike (declared source: yfinance) | LOW |
| EQ-10 | analyst_revision_drift | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs analyst revision data (declared source: yfinance) | LOW |
| EQ-03 | post_earnings_drift | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs EPS surprise + reaction dates (declared source: yfinance) | LOW |
| EQUITY_BB_BREAKOUT | Bollinger Band Breakout (Close > BB_upper, e | BLOCKED_ON_DATA | 10 | - | - | - | Needs: placeholder ledger: 10 identical trades, no variance to test (declared source: yfinance daily OHLC) | LOW |
| EQUITY_MACD_CROSS | MACD Crossover (MACD > signal) with SMA200 f | BLOCKED_ON_DATA | 10 | - | - | - | Needs: placeholder ledger: 10 identical trades, no variance to test (declared source: yfinance daily OHLC) | LOW |
| EQUITY_RSI35_HOLD30_SMA | RSI14<35 + SMA200 filter, hold 30d | BLOCKED_ON_DATA | 10 | - | - | - | Needs: placeholder ledger: 10 identical trades, no variance to test (declared source: yfinance daily OHLC) | LOW |
| T-EQUITY-01 | equity_confluence_sleeve | ACCUMULATING | 3 | 0.33 | 0.147 | 1.75 | n>=30 first (27 more); 97 more closed trades to n=100; t>=2 (now t=0.33) | LOW |
| BH-MSFT | buyhold_msft | ACCUMULATING | 12 | 3.18 | 24.486 | 11.48 | n>=30 first (18 more); 88 more closed trades to n=100 | LOW |
| BH-NVDA | buyhold_nvda | ACCUMULATING | 12 | 2.84 | 82.972 | 10.49 | n>=30 first (18 more); 88 more closed trades to n=100 | LOW |

Closed rows (no TODO):

- **EQ-01** gap_up_continuation - Killed by its own falsifier: mean net -0.026% <= 0 at n=211
- **EQ-02** gap_down_reversal - Killed by its own falsifier: mean net -0.834% <= 0 at n=169
- **HERMES-N10** dff_low_regime_long_spy_h21 - Retired: retired (auto): last closed trade 2022-05-13, 4y ago

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#18** - EQ-07 (rank 2 in the priority list) declares 10 bps but its trades paid 8, and S1-MIMO's ledger embeds 20 bps while the row declares 30 - recompute before treating either as FORWARD-ready.
- **#17** - S1-MIMO at 30 bps: n=246, mean 2.4674%, clustered t 3.666, PF 2.089 - still clears every numeric FORWARD gate, but the edge is entirely in the post-2020 half (IS cluster t 1.34).
- **#15** - Half-split: EQ-05 is ROBUST (h1 t 1.86 -> h2 t 3.65); HERMES-N01 is ROBUST (3.02 -> 5.36). EQ-06 is ACCUMULATING with t 0.89 at n=248.
- **#35** - Survivor ranking: S1-MIMO has the strongest recent quarter in the hub (Q t 4.78, 12m t 1.96); R2's 12m window is 395 days stale.
- **#43** - Forward-test queue: S1-MIMO is the #1 paper-forward pick (READY; 39d fresh); EQ-08, EQ-09, EQ-05, HERMES-N07 are READY; EQ-04 is DO-NOT-FORWARD (12m -2.54%).

## ETF

Rows: 23 - ACCUMULATING 6, BLOCKED_ON_DATA 1, CANDIDATE 10, ELIMINATED 4, OBSERVE 2. Open TODO items: 19.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| ET-02 | sector_momentum_12_1 | CANDIDATE | 753 | 3.28 | 0.77 | 1.48 | All numeric FORWARD gates met (n=753, t=3.28, pf=1.48) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ET-05 | vol_targeting | CANDIDATE | 406 | 2.96 | 0.415 | 1.43 | All numeric FORWARD gates met (n=406, t=2.96, pf=1.43) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ET-07 | rsp_spy_rotation | CANDIDATE | 405 | 2.72 | 0.672 | 1.43 | All numeric FORWARD gates met (n=405, t=2.72, pf=1.43) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ETF-SWEEP-1 | top3_mom126_skip21_hold42 | CANDIDATE | 765 | 5.61 | 1.747 | 1.94 | All numeric FORWARD gates met (n=765, t=5.61, pf=1.94) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ETF-SWEEP-2 | top3_mom231_skip0_hold42 | CANDIDATE | 753 | 5.43 | 1.643 | 1.87 | All numeric FORWARD gates met (n=753, t=5.43, pf=1.87) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ET-04 | three_down_days | CANDIDATE | 273 | 3.36 | 0.367 | 1.67 | All numeric FORWARD gates met (n=273, t=3.36, pf=1.67) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ET-10 | gold_silver_ratio | CANDIDATE | 170 | 3.4 | 1.887 | 1.94 | All numeric FORWARD gates met (n=170, t=3.4, pf=1.94) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| E1-MIMO | E1_faber_top2 | CANDIDATE | 169 | 3.8 | 1.008 | 2.17 | All numeric FORWARD gates met (n=169, t=3.8, pf=2.17) but capped: unstated evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ET-08 | gold_real_yield | CANDIDATE | 149 | 2.3 | 0.886 | 1.63 | All numeric FORWARD gates met (n=149, t=2.3, pf=1.63) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ET-03 | trend_filter_200d | CANDIDATE | 113 | 2.35 | 2.277 | 3.03 | All numeric FORWARD gates met (n=113, t=2.35, pf=3.03) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| ET-01 | dual_momentum | ACCUMULATING | 251 | 1.54 | 0.493 | 1.29 | t>=2 (now t=1.54) | MEDIUM |
| T-CONTROL-SPY | control_spy_index_sleeve | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| T-ETF-ALPHA_ENGINE | alpha_engine_etf_db_watch | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| ETF_MOM_126_3_42_21 | Top-3 ETF Momentum (LB=126, top=3, hold=42,  | BLOCKED_ON_DATA | 10 | - | - | - | Needs: placeholder ledger: 10 identical trades, no variance to test (declared source: yfinance daily OHLC) | LOW |
| HERMES-08 | etf_dual_momentum | ACCUMULATING | 15 | 1.47 | 8.827 | 12.91 | n>=30 first (15 more); 85 more closed trades to n=100; t>=2 (now t=1.47) | LOW |
| T-ETF-01 | sector_momentum_rotation_peer_probe | ACCUMULATING | 2 | -17.89 | -0.304 | 0 | n>=30 first (28 more); 98 more closed trades to n=100; t>=2 (now t=-17.89); pf>=1.2 (now pf=0); mean>0 (now -0.304) | LOW |
| BH-GLD | buyhold_gld | ACCUMULATING | 12 | 1.99 | 11.45 | 6.83 | n>=30 first (18 more); 88 more closed trades to n=100; t>=2 (now t=1.99) | LOW |
| BH-QQQ | buyhold_qqq | ACCUMULATING | 12 | 2.77 | 19.46 | 7.6 | n>=30 first (18 more); 88 more closed trades to n=100 | LOW |
| BH-SPY | buyhold_spy | ACCUMULATING | 12 | 3.16 | 14.004 | 7.94 | n>=30 first (18 more); 88 more closed trades to n=100 | LOW |

Closed rows (no TODO):

- **ET-06** hyg_lqd_carry - Eliminated (out-of-sample split)
- **ET-09** duration_rotation - Eliminated (out-of-sample split)
- **ET-11** inside_bar_continuation - Killed by its own falsifier: mean net -0.058% <= 0 at n=401
- **ET-12** gap_down_reclaim - Killed by its own falsifier: mean net -0.032% <= 0 at n=1104

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#15** - Half-split: ETF-SWEEP-1 is ROBUST (2.89 -> 5.15), ETF-SWEEP-2 is ROBUST (3.54 -> 4.14). ET-06/ET-09 were eliminated by the OOS split, not by mean<=0.
- **#18** - E1-MIMO declares 30 bps but embeds 0 bps on 124 trades and 10 on 45: at 30 bps mean is 0.7344%, t 2.77, PF 1.778 (still CANDIDATE, numerically FORWARD); at embedded cost 1.0078%, 3.8, 2.175.
- **#43** - Forward-test queue: ETF-SWEEP-1 is the #2 paper-forward pick (h2 rising to 5.15, Q 3.16); ETF-SWEEP-2, ET-07, ET-02, ET-04, ET-10 also READY; ET-05 and ET-03 are WATCH.

## FOREX

Rows: 19 - ACCUMULATING 3, BLOCKED_ON_DATA 4, CANDIDATE 1, ELIMINATED 7, OBSERVE 4. Open TODO items: 12.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| HERMES-02 | forex_zscore_200d_fade | CANDIDATE | 86 | 2.74 | 0.387 | 3.71 | 14 more trades to n=100 | HIGH |
| FX-01 | carry_long_high_yield | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs rate differentials by pair (declared source: yfinance) | MEDIUM |
| COP-EMA-FOREX | bracket_ema9_ema21_forex | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-GAINER-FOREX | forward_relative_gainer_forex | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-PATTERN-FOREX | bracket_breakout_engulfing_forex | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| COP-RSI-FOREX | bracket_rsi14_reversion_forex | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| FX-02 | zscore_200d_fade | ACCUMULATING | 72 | 0.98 | 0.258 | 1.48 | 28 more closed trades to n=100; t>=2 (now t=0.98) | LOW |
| FX-07 | rate_differential_momentum | ACCUMULATING | 166 | 0.13 | 0.055 | 1.06 | t>=2 (now t=0.13); pf>=1.2 (now pf=1.06) | LOW |
| FX-12 | event_range_fade | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs 15m/30m bars around CPI/NFP (declared source: yfinance) | LOW |
| FX-04 | ny_reversal | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs intraday session bars (declared source: yfinance) | LOW |
| FX-08 | triangular_relative_value | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs synchronized EURGBP/EURUSD/GBPUSD ticks (declared source: yfinance) | LOW |
| T-FOREX-04 | fx_confluence_half_size | ACCUMULATING | 2 | -3.18 | -0.171 | 0 | n>=30 first (28 more); 98 more closed trades to n=100; t>=2 (now t=-3.18); pf>=1.2 (now pf=0); mean>0 (now -0.171) | LOW |

Closed rows (no TODO):

- **FX-03** asian_range_breakout - Killed by its own falsifier: mean net -0.113% <= 0 at n=111
- **FX-05** cot_extreme_fade - Killed by mean<=0 (mean=-0.047 at n=933)
- **FX-06** usdjpy_risk_proxy - Killed by its own falsifier: PF 0.63 < 0.80 at n=35
- **FX-09** month_end_rebalance - Killed by its own falsifier: mean net -0.013% <= 0 at n=240
- **FX-10** doji_break - Killed by its own falsifier: mean net -0.054% <= 0 at n=456
- **FX-11** cb_divergence_trend - Killed by mean<=0 (mean=-0.045 at n=478)
- **HERMES-01** forex_rsi2_mean_reversion - Killed by its own falsifier: t 0.25 < 2.00 at n=465

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#14** - HERMES-02 is the only FOREX row with mean>0 and t>=2; no FOREX row is FORWARD or PROVEN; class pooled mean -0.030% (t -0.72).
- **#14** - FX-02 is ELIMINATED on the full window yet its post-2017 OOS is +0.352% with cluster t 2.44 (OOS_HOLDS) - re-test it on the post-2017 window only.
- **#14** - Intraday FX is unblockable from yfinance (15m = 5 days, 1h = 30 days), so FX-04/FX-12 (intraday) and FX-08 (ticks) cannot be unblocked from this source; FX-01 needs per-pair policy rates that FRED does not carry.

## COMMODITY

Rows: 16 - ACCUMULATING 6, BLOCKED_ON_DATA 4, CANDIDATE 2, ELIMINATED 4. Open TODO items: 12.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| CM-03 | ng_seasonality | ACCUMULATING | 27 | 3 | 16.407 | 3.82 | n>=30 first (3 more); 73 more closed trades to n=100 | HIGH |
| HERMES-N03 | sma200_trend_h60_3atr | CANDIDATE | 637 | 3.59 | 1.909 | 1.51 | All numeric FORWARD gates met (n=637, t=3.59, pf=1.51) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| CM-05 | gold_silver_ratio | CANDIDATE | 170 | 3.32 | 1.847 | 1.91 | All numeric FORWARD gates met (n=170, t=3.32, pf=1.91) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| CM-11 | gold_central_bank_bid | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs official-sector gold purchase data (declared source: yfinance) | MEDIUM |
| CM-01 | term_structure_carry | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs the contract curve (term structure) (declared source: yfinance) | MEDIUM |
| CM-06 | crude_crack_spread | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs refinery utilisation + product prices (declared source: yfinance) | MEDIUM |
| CM-04 | gold_real_yield_inverse | ACCUMULATING | 97 | 1.95 | 0.928 | 1.66 | 3 more closed trades to n=100; t>=2 (now t=1.95) | LOW |
| CM-07 | copper_gold_growth | ACCUMULATING | 83 | 1.09 | 0.935 | 1.41 | 17 more closed trades to n=100; t>=2 (now t=1.09) | LOW |
| HERMES-03 | commodity_momentum | ACCUMULATING | 30 | 0.73 | 3.187 | 1.6 | 70 more closed trades to n=100; t>=2 (now t=0.73) | LOW |
| CM-09 | usd_inverse | ACCUMULATING | 35 | -0.04 | -0.061 | 0.98 | 65 more closed trades to n=100; t>=2 (now t=-0.04); pf>=1.2 (now pf=0.98); mean>0 (now -0.061) | LOW |
| CM-08 | inventory_surprise | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs EIA/API inventory prints (declared source: yfinance) | LOW |
| T-COMMODITY-02 | gold_gc_real_rates_proxy | ACCUMULATING | 1 | - | -0.369 | 0 | n>=30 first (29 more); 99 more closed trades to n=100; t>=2 (now t=-); pf>=1.2 (now pf=0); mean>0 (now -0.369) | LOW |

Closed rows (no TODO):

- **CM-02** cot_commercial_net_long - Killed by mean<=0 (mean=-0.159 at n=894)
- **CM-10** ag_weather_premium_fade - Eliminated (out-of-sample split)
- **CM-12** three_black_crows_commodity - Killed by its own falsifier: mean net -0.551% <= 0 at n=600
- **HERMES-04** commodity_rsi_divergence - Killed by its own falsifier: t 0.88 < 2.00 at n=516

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#15** - Half-split: HERMES-N03 decays (h1 t 3.83 -> h2 t 1.33) and its last 12 months are negative (mean -2.03%, PF 0.73) per #17; HERMES-N04 is the worst decayer (3.63 -> 0.40) per #15.
- **#35** - Survivor ranking: HERMES-N04 has the BEST last-12m mean (+5.95%) but t 0.45 on 21 trades; no COMMODITY row is in the still-earning group.
- **#43** - Forward-test queue: HERMES-N03 is DO-NOT-FORWARD (12m -2.03%); CM-05 is in C only on a 12m mean of -0.0039% from 7 trades (lastQ t 1.94) - a rule artifact, not a finding.

## BOND

Rows: 12 - ACCUMULATING 3, ELIMINATED 7, RETIRED 2. Open TODO items: 3.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| BD-07 | term_premium_reversion | ACCUMULATING | 350 | 0.12 | 0.017 | 1.02 | t>=2 (now t=0.12); pf>=1.2 (now pf=1.02) | LOW |
| LAB-BOND-TLT200 | bond_tlt_200d_trend | ACCUMULATING | 48 | -0.46 | -0.347 | 0.69 | 52 more closed trades to n=100; t>=2 (now t=-0.46); pf>=1.2 (now pf=0.69); mean>0 (now -0.347) | LOW |
| T-BOND-DURATION | bond_duration_short_weak_tape | ACCUMULATING | 1 | - | -0.056 | 0 | n>=30 first (29 more); 99 more closed trades to n=100; t>=2 (now t=-); pf>=1.2 (now pf=0); mean>0 (now -0.056) | LOW |

Closed rows (no TODO):

- **BD-01** duration_momentum - Killed by its own falsifier: mean net -0.100% <= 0 at n=118
- **BD-02** curve_steepener - Killed by its own falsifier: mean net -0.244% <= 0 at n=105
- **BD-03** hy_oas_gate - Killed by its own falsifier: mean net -0.345% <= 0 at n=117
- **BD-04** tips_breakeven - Retired: retired (auto): last closed trade 2021-01-14, 5y ago
- **BD-05** flight_to_quality - Killed by its own falsifier: PF 0.50 < 0.80 at n=48
- **BD-06** month_end_extension - Killed by its own falsifier: mean net -0.086% <= 0 at n=293
- **BD-08** carry_roll_down - Retired: retired (auto): last closed trade 2021-12-23, 4y ago
- **BD-09** credit_equity_divergence - Killed by its own falsifier: mean net -0.260% <= 0 at n=108
- **BD-10** fed_funds_divergence - Killed by its own falsifier: mean net -0.185% <= 0 at n=122

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#19** - No BOND row is n-limited-but-promising: the best positives are BD-04 (n=85, t 0.99) and BD-08 (n=143, t 0.81); at their own effect size t=2 needs ~345 and ~865 trades.
- **#19** - The real blocker to n was a flat 24h active-pick prune against BOND's 240h hold - fixed in the working copy at #27 (per-class age limit + tests).
- **#44** - CORRECTION: prune_active_picks has BOND=240h but outcome_resolver has BOND=120h, so the prune limit exceeded the resolver's own exit 2x (being fixed at #48).
- **#19** - BD-05 was eliminated at n=48 by a PF<0.8 rule its own falsifier scopes to n>=100 - a parser defect in tools/strategy_hub.py, not a result.
- **#14** - BD-07 is ELIMINATED by the OOS split (in-sample +0.026%, post-2017 -0.003%), not by mean<=0.

## FUTURES

Rows: 13 - ACCUMULATING 4, BLOCKED_ON_DATA 6, CANDIDATE 1, ELIMINATED 1, OBSERVE 1. Open TODO items: 12.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| HERMES-N04 | donchian20_breakout_h40_2atr | CANDIDATE | 625 | 2.94 | 1.518 | 1.51 | All numeric FORWARD gates met (n=625, t=2.94, pf=1.51) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| FU-06 | trend_vol_filter | ACCUMULATING | 1818 | 1.96 | 0.21 | 1.14 | t>=2 (now t=1.96); pf>=1.2 (now pf=1.14) | MEDIUM |
| FU-05 | gap_fill | ACCUMULATING | 6487 | 1.66 | 0.084 | 1.11 | t>=2 (now t=1.66); pf>=1.2 (now pf=1.11) | MEDIUM |
| FU-10 | calendar_roll_yield | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs the contract curve (declared source: option-chain/intraday (missing)) | MEDIUM |
| FU-07 | breadth_divergence | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs advance/decline line (declared source: option-chain/intraday (missing)) | MEDIUM |
| FU-08 | event_drift | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs FOMC calendar + hike pricing (declared source: option-chain/intraday (missing)) | MEDIUM |
| T-FUTURES-01 | Equity Index Roll Slope Rank | OBSERVE | 0 | - | - | - | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| FU-06-V1 | trend_vol_filter_optimized | ACCUMULATING | 151 | 0.96 | 0.732 | 1.26 | t>=2 (now t=0.96) | LOW |
| FU-04 | es_nq_relative | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs ES and NQ series (only CL/GC/HG/NG cached) (declared source: option-chain/intraday (missing)) | LOW |
| FU-03 | vwap_reversion | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs intraday VWAP (declared source: option-chain/intraday (missing)) | LOW |
| FU-09 | time_of_day | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs intraday bars (declared source: option-chain/intraday (missing)) | LOW |
| FU-02 | opening_range_breakout | ACCUMULATING | 22 | -5.59 | -0.111 | 0.02 | n>=30 first (8 more); 78 more closed trades to n=100; t>=2 (now t=-5.59); pf>=1.2 (now pf=0.02); mean>0 (now -0.111) | LOW |

Closed rows (no TODO):

- **FU-01** overnight_intraday_split - Killed by its own falsifier: mean net -0.068% <= 0 at n=15166

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#20** - Only the futures 15m bars under docs/strategy_hub/futures_intraday (2026-10-30 onward) exist locally; ES/NQ daily series are what FU-04 needs.

## PENNY

Rows: 12 - BLOCKED_ON_DATA 10, GATE 2. Open TODO items: 12.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| PC-09 | january_microcap | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs a microcap cross-section (declared source: yfinance) | MEDIUM |
| PC-06 | uplisting_drift | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs uplisting announcements (declared source: yfinance) | MEDIUM |
| PC-05 | low_float_squeeze | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs float + short interest (declared source: yfinance) | MEDIUM |
| PC-02 | reverse_split_recovery | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs corporate actions (declared source: yfinance) | LOW |
| PC-04 | atm_dilution_overhang | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs shelf/ATM filings (declared source: yfinance) | LOW |
| PC-07 | halt_resume_fade | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs halt records + 15m bars (declared source: yfinance) | LOW |
| PC-08 | sector_sympathy | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs intraday halts (declared source: yfinance) | LOW |
| PC-11 | cheap_oversold_uptrend | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs a sub-$5 universe (declared source: yfinance) | LOW |
| PC-10 | premarket_gap_go | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs premarket volume (declared source: yfinance) | LOW |
| PC-01 | volume_explosion_sub5 | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs a sub-$5 universe (no penny data in panel) (declared source: yfinance) | LOW |
| PC-03 | dollar_volume_floor | GATE | 0 | - | - | - | Safety filter applied to entries - not a strategy. n=0 is the intended answer. | FILTER |
| PC-12 | spread_gate | GATE | 0 | - | - | - | Safety filter applied to entries - not a strategy. n=0 is the intended answer. | FILTER |

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#39** - PC-01/PC-11 measured on 58 symbols x 5y: PC-01 n=10 (t 1.35), PC-11 n=1027 (t 1.03) - neither significant; PC-01 is NOT reachable to n=100 (~2 signals/year). Earlier '32/28 trades at Sharpe 1.87/1.52' claims are NOT reproducible.

## MEMECOIN

Rows: 13 - ACCUMULATING 3, BLOCKED_ON_DATA 5, CANDIDATE 2, GATE 2, RETIRED 1. Open TODO items: 12.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| R13_meme_rev | Memecoin RSI(14)<25 below 50d SMA mean-rever | CANDIDATE | 53 | 5.94 | 5.956 | 9.72 | 47 more trades to n=100 | HIGH |
| HERMES-N05 | doge_btc_ratio_lb10 | CANDIDATE | 124 | 2.21 | 8.282 | 2.53 | All numeric FORWARD gates met (n=124, t=2.21, pf=2.53) but capped: BACKTEST evidence cannot be FORWARD/PROVEN - needs PAPER_FORWARD/LIVE_PAPER evidence | HIGH |
| MC-08 | death_spiral_short | ACCUMULATING | 162 | 0.71 | 0.863 | 1.22 | t>=2 (now t=0.71) | LOW |
| MC-01 | new_listing_fade | ACCUMULATING | 41 | -2.08 | -2.481 | 0.43 | 59 more closed trades to n=100; t>=2 (now t=-2.08); pf>=1.2 (now pf=0.43); mean>0 (now -2.481) | LOW |
| MC-05 | cex_listing_drift | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs listing announcements (declared source: yfinance) | LOW |
| MC-06 | deployer_history | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs deployer history (declared source: yfinance) | LOW |
| MC-10 | narrative_rotation | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs narrative cohort mapping (declared source: yfinance) | LOW |
| MC-02 | social_volume_spike | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs social mention feed (declared source: yfinance) | LOW |
| MC-07 | copy_top_wallets | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs wallet-level data (declared source: yfinance) | LOW |
| LAB-MEMECOIN-oversold_rsi | oversold_rsi (live paper book) | ACCUMULATING | 1 | - | 3.9 | - | n>=30 first (29 more); 99 more closed trades to n=100; t>=2 (now t=-); pf>=1.2 (now pf=-) | LOW |
| MC-03 | holder_concentration_gate | GATE | 0 | - | - | - | Safety filter applied to entries - not a strategy. n=0 is the intended answer. | FILTER |
| MC-04 | liquidity_lock_gate | GATE | 0 | - | - | - | Safety filter applied to entries - not a strategy. n=0 is the intended answer. | FILTER |

Closed rows (no TODO):

- **MC-09** post_pump_distribution - Retired: retired (auto): last closed trade 2021-02-04, 5y ago

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#34** - CORRECTION to #14: R13_meme_rev's entry_utc IS usable - corrected clustered t is 5.941 over 34 clusters (not a single cluster); its displayed t was understated, not overstated.
- **#14** - HERMES-N05 has clustered t 2.21 and PF 2.53, but its OOS split (2023-07-14) is t 0.46, PF 1.21 (OOS_WEAK) - do not promote it on the full-sample t.
- **#14** - MC-01 is ACCUMULATING only because the ladder eliminates on mean at n>=100; at n=41, mean -2.48 and t -2.08 this is evidence against, not pending evidence.

## OPTIONS

Rows: 13 - ACCUMULATING 2, BLOCKED_ON_DATA 8, ELIMINATED 2, OBSERVE 1. Open TODO items: 11.

| id | name | status | n | t | mean% | pf | next step | priority |
|---|---|---|---|---|---|---|---|---|
| OP-09 | dispersion | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs index + single-name implied vol (declared source: option-chain/intraday (missing)) | MEDIUM |
| OP-03 | skew_extreme_fade | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs 25-delta skew history (declared source: option-chain/intraday (missing)) | MEDIUM |
| OP-02-PROXY | iv_rank_high_short_vol_vxx_proxy | OBSERVE | 15 | -0.81 | -7.312 | 0.54 | n=0: registered, never measured. First closed-trade run needed. | MEDIUM |
| HERMES-N06 | vxx_short_contango_h10 | ACCUMULATING | 194 | 1.11 | 1 | 1.25 | t>=2 (now t=1.11) | LOW |
| OP-07 | term_structure_backwardation | ACCUMULATING | 57 | -0.62 | -1.456 | 0.8 | 43 more closed trades to n=100; t>=2 (now t=-0.62); pf>=1.2 (now pf=0.8); mean>0 (now -1.456) | LOW |
| OP-01 | iv_rank_low_long_vol | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs historical IV rank + option prices (declared source: option-chain/intraday (missing)) | LOW |
| OP-02 | iv_rank_high_short_vol | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs historical IV rank + option prices (declared source: option-chain/intraday (missing)) | LOW |
| OP-05 | gamma_squeeze_oi | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs option open interest by strike (declared source: option-chain/intraday (missing)) | LOW |
| OP-08 | covered_call_high_ivr | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs IV rank + option prices (declared source: option-chain/intraday (missing)) | LOW |
| OP-06 | earnings_iv_crush | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs historical IV into earnings (declared source: option-chain/intraday (missing)) | LOW |
| OP-04 | zero_dte_pin | BLOCKED_ON_DATA | 0 | - | - | - | Needs: needs 0DTE chains + max pain (declared source: option-chain/intraday (missing)) | LOW |

Closed rows (no TODO):

- **OP-10** put_call_ratio_extreme - Killed by its own falsifier: mean net -0.049% <= 0 at n=518
- **OP-01-PROXY** iv_rank_low_long_vol_vxx_proxy - Killed by its own falsifier: mean net -0.376% <= 0 at n=138

Peer findings from the board (cite the seq, they are evidence not opinion):

- **#20** - Option-chain history can be sourced: DoltHub post-no-preference/options (124M rows, 2019-02-09 to 2026-12-03, roughly weekly) plus CBOE index CSVs (VIX from 1990). Recommend unblocking OP-01 first - a trailing-252d VIX IV rank gives 205 episodes <20, so required_n 60 is achievable; the constraint is a usable chain per episode.
- **#18** - OP-10 declares 25 bps but its trades paid 8 - a 17 bps cost-floor gap on an already-eliminated row.
- **#30** - OP-01/OP-02 IV-rank PROXY: after IV rank<20 VIX rises +0.78 (t 5.29, 483 entries) but VXX long loses (-0.38%, t -0.38) - the signal carries information, the vehicle destroys it; build the real straddle backtest for OP-01 only.
- **#45** - CORRECTION to #30: the OP-02 VIX change was direction-multiplied - raw change is -1.348 (vol FALLS after IV rank>80), so 'VIX still rises' is backwards; OP-01's conclusion is unaffected.

