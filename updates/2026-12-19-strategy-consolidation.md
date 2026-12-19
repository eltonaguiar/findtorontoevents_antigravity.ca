# Strategy consolidation — backtest vs forward (2026-12-19)

Compiled by Freebuff (Buffy). Read-only review. No sheet verdict changes, no capital, no orders.

Sources read fresh on 2026-12-19:
- Google Sheet 1 `Trading Edge Tracker` (forwards, live rollup) and Sheet 2 `Per-Asset-Class Plan Tracker` (plan + work log).
- `findtorontoevents.ca/audit` (`dashboard_data.json`), `/audit2` (`audit2_forward.json`, `audit2_pods.json`), `/audit3` (`audit3_ledger.json`, `forward_book.json`), `/audit4` (`audit4_data.json` and local JSON sidecars, latest 2026-12-16).
- GitHub `eltonaguiar/findtorontoevents_antigravity.ca` (`docs/strategy_hub/strategies.json`, `forward_progress.json`, `audit_dashboard/data/validation_gate_by_class.json`).
- GitHub `eltonaguiar/antigravity_review_Nov192026` (`docs/strategies_tournament.json`, `docs/BEST_PER_CLASS_2026-12-14.md`).
- MySQL `mysql.50webs.com`: `ejaguiar1_backtests`, `ejaguiar1_stocks`.
- Carry forward ledger on Windows host (via ssh `win081g9oh`): `C:\Users\zerou\repos\carry-forward\forward_ledger.jsonl`.

## Bottom line

No strategy is proven. 0 of 10 asset classes are money-ready. 0 cells/strategies pass the full gate (forward sample, cost stress, DSR multiple-testing, split-half, drawdown, Monte Carlo/PBO). The best numbers are all backtest or holdout numbers. Forward samples are too small (n < 100 everywhere) or negative.

Consensus across all six evidence sources agrees on this point.

## Gate results at a glance

| Source | Result |
|---|---|
| `/audit` readiness | 0 tier-2 proven cards; CRYPTO PF 0.25 over 25,730 ledger rows; kill switch killed 56 of 69 evaluated strategies (81.2%) |
| `/audit` permutations | 0 of 15 cross-strategy and 0 of 13 cross-system nulls "highly trusted" |
| `/audit2` forward | 8 pods, all status "observe"; largest n=25, none gate-ready; H-119 (n=442) fails PF CI-LB 0.948 and IR 0.051 |
| `/audit3` ledger | 65 cells tested of 372: 0 proven, 1 CANDIDATE, 55 WEAK, 9 KILL, 307 insufficient n |
| `/audit3` forward book | 26 entries, 0 resolved |
| `/audit4` | 0 PROVEN of 365 cells; 7 of 10 classes non-empty |
| Strategy hub | 296 strategies: 19 CANDIDATE, 4 GATE (gates, not strategies), 0 PROVEN; `money_ready=false` |
| Strategy hub forward tests | 8 pre-registered tests; 0 realized round trips except KYT-05 FOREX n=9; open positions all negative |
| Validation gate (`validation_gate_by_class.json`) | overall `reject`; CRYPTO H-119 n=442 PF 1.298 DSR 0.546 ruin P 0.522 -> reject; ETF/COMMODITY insufficient |
| antigravity_review | 0 of 6 classes promotable; class PBO 0.32-0.50 (at the overfitting line) |
| MySQL forward ledger (`trading_picks`, 14d) | 91,215 closed, avg P&L -0.0065%/trade, PF 0.77 |
| Sheet 1 | 85 picks, 59 open, 0 closed, WR 37.65%, feed AGING, 26 OPEN-STALE rows |

## Top leads, ranked by evidence quality (not by backtest return)

### 1. CRYPTO funding carry BTC/ETH/SOL (best statistical lead, forward test running)

- Backtest (HERMES, 2026-12-18): BTC delta-neutral long spot / short perp, 2019-2026 daily. 11.24%/yr, Sharpe 7.12, t=19.2. OOS 2023+ 7.08%/yr t=25.1. Max DD -2.33%. ETH same OOS 7.09%. BTC+ETH pair 12.23%/yr Sharpe 8.40 OOS 7.09%. Basis convergence -0.09%/yr (negligible).
- Cost/leverage: at 2x perp margin with yield-bearing collateral (LDUSDT/RWUSD), OOS ROE ~6.15%/yr; clears the 4.3% T-bill hurdle only with yield-bearing collateral or leverage >=2x. Breakeven margin 65%.
- Warning: the repo tournament variant `funding_carry_btc` (different rule: exit when funding <= 0, 20bp/episode cost) shows OOS -20.9% and Sharpe -6.5 with 223 trades. That is a different, higher-turnover rule. Do not mix the two numbers.
- Monte Carlo / multiplicity: not recorded for this variant in the sources read. It is 1 of several funding-carry trials in the sheet, so DSR must be computed.
- Forward: `H-2026-12-18-CARRY-01` is the only lead with a pre-registered day-0 row. Ledger has 3 lines (entry + 2 daily marks):
  - 2026-12-18: entry spot 45,697.75, perp 45,675.26, basis -4.92bp, funding 9.56e-5/8h. Mark: basis -5.77bp, cum P&L +0.0085%.
  - 2026-12-19: basis -4.21bp, 1 funding payment 9.26e-5, cum P&L +0.0021%.
  - Gates: day-30 CI-LB of daily carry > 0 (~2027-01-17), day-60 same; kill on rolling-50 funding mean < 0.3bp or basis breach > 5%. Promotion needs n >= 100 forward days.
- Verdict: NOT PROVEN. Best lead. Wait for the ledger.

### 2. ETF/Equity momentum and mean-reversion candidates (backtest OOS_HOLDS, no forward rows)

From `docs/strategy_hub/strategies.json`, CANDIDATE rows where the holdout survived (`OS_HOLDS`):

| Class | Strategy | n | Mean net %/trade | t | PF | Holdout n | Holdout mean % | Holdout cluster t | Cost bps RT |
|---|---|---|---|---|---|---|---|---|---|
| ETF | top3_mom126_skip21_hold42 | 768 | 1.71 | 2.26 | 1.91 | 308 | 2.14 | 4.07 | 8 |
| ETF | top3_mom231_skip0_hold42 | 756 | 1.60 | 2.75 | 1.84 | 303 | 1.68 | 3.17 | 8 |
| ETF | top3_mom126_skip21_hold84 + SPY>200dSMA | 417 | 4.36 | 3.35 | 3.45 | 167 | 4.94 | 4.89 | 8 |
| EQUITY | ta_candle_mom_12_1_h20_eq | 1191 | 2.14 | 5.22 | 1.67 | 477 | 2.22 | 5.07 | 10 |
| EQUITY | ta_candle_rsi2_lt10_h5_eq | 3331 | 0.55 | 4.87 | 1.28 | 1333 | 0.57 | 3.53 | 10 |
| EQUITY | ta_candle_donchian55_h20_eq | 483 | 2.90 | 5.08 | 2.04 | 194 | 2.67 | 4.08 | 10 |
| EQUITY | Altria (PM) RSI14<25, 10d | 269 | 1.54 | 2.53 | 2.83 | 108 | 2.40 | 6.55 | 30 (per source; check) |
| EQUITY | Eli Lilly (LLY) RSI14<30, 10d | 410 | 2.24 | 2.56 | 2.88 | 164 | 3.60 | 6.61 | 30 (per source; check) |
| CRYPTO | R3 BTC-regime-gated breakout | 329 | 11.23 | 3.37 | 3.35 | 132 | 6.02 | 2.24 | 40 |
| CRYPTO | sma50_trend_h20_2atr | 386 | 6.37 | 2.57 | 2.30 | 155 | 3.28 | 2.64 | 20 |

CANDIDATE rows with holdout verdict `OOS_WEAK` (do not promote): Bollinger(20,2) breakout v3 (n=375, holdout t 1.57), keltner_up_h10 (n=289, t 1.98), donchian20_h10 (n=273, t 1.81), bb_break_up_h10 (n=246, t 1.40), ta_candle_range_break_h10 (n=214, t 1.10), vol_squeeze_trend q0.20 h30 (n=233, holdout t 4.28 but verdict WEAK), January microcap (n=154, t 1.54).

Forward evidence for these: none. All 8 pre-registered forward tests have 0 realized round trips (except FOREX KYT-05 n=9, mean +1.93%, tiny). Open FOREX positions are -1.3% to -3.5%. Staleness: keltner/donchian/bb/ta_candle rows last closed 2026-10-02 (78 days stale); Bollinger v3 last 2026-10-30 (50 days); only the ETF momentum rows are fresh (last 2026-12-14, 5 days).

What buyers pay: these are n >= 100 with holdout t > 3 on equity/ETF. That is the strongest backtest block. But no forward test exists, so they do not pass the promotion gate.

### 3. CRYPTO breakout CANDIDATE from audit3 (n too small)

- `prediction_market_consensus` SHORT: n=37, PF 5.11, net +1.52%/trade, net CI [+0.57, +2.24], DSR 0.932 (below 0.95), split-half stable, top symbol share 29.7%, single source. It is the only CANDIDATE cell out of 372. Verdict: needs n>=100 and forward rows. Not proven.

### 4. FUTURES Fu Multi Trend (small n)

- n=40, mean +17.21%/trade, t=2.56, PF 10.28, no holdout block. OOS n=14. Verdict: too small. Not proven.

### 5. Sheet ideas

- `dip_buy_3bar_5pct`: n=334 non-overlapping, avg +0.905%, t=3.08, CI [+0.33%, +1.47%]. Multiplicity check FAILS narrowly. Paper watch only.
- `insider_purchase_mirror`: n=198, 20d excess +2.50%, WR 58.1%, PF 2.03, t=3.09 (clears the ~2.45 bar for 20 trials). BAC row had a stale entry price.

### 6. Repo tournament (antigravity_review)

- Walk-forward OOS: 2 of 6 positive.
  - quality_screen_equity: OOS CAGR 14.09%, Sharpe 0.91, PF 2.71, n=65, +69.2% vs benchmark +76.7%. Trails buy-and-hold.
  - regime_momentum_spy: OOS CAGR 12.73%, Sharpe 0.60, PF 6.85, n=16, +61.4% vs benchmark +78.7%. Trails buy-and-hold.
  - Negative OOS: session_breakout_scalp_btc15m (-28.4%), btc5m (-16.0%), mr_zscore_btc1d (-13.5%), funding_carry_btc variant (-20.9%).
- Class PBO (probability of backtest overfitting; < 0.5 is the bar): COMMODITY 0.324, FOREX 0.362, CRYPTO 0.443, ETF 0.456, EQUITY 0.500. All at or near the line.
- Best per class: CRYPTO sign-ensemble Sharpe 0.816-0.900; EQUITY KELT PF 1.343 n=37; ETF KELT PF 2.503 n=28; FUTURES ledger net PF 1.25 n=103 (n<150). COMMODITY/FOREX nothing usable.

## Cross-source consensus

| Lead | Backtest | Holdout / OOS | Forward | Monte Carlo / multiplicity | Consensus |
|---|---|---|---|---|---|
| CRYPTO funding carry | Strong (OOS 7.1%/yr, Sharpe ~7-8) | OOS positive | 2 marks, +0.0021% | Not recorded; needs DSR | NOT PROVEN — best lead, forward running |
| ETF momentum top3 (hold42/hold84) | n=768, PF 1.91 | OOS_HOLDS | 0 rows | No PBO shown here | CANDIDATE — backtest only |
| EQUITY ta_candle mom / rsi2 | n=1191 / 3331, t 3.5-5.1 | OOS_HOLDS | 0 rows | No PBO shown here | CANDIDATE — backtest only |
| EQUITY LLY / PM RSI reversion | n=410 / 269, t 2.5-2.6 | OOS_HOLDS | 0 rows | High t in holdout | CANDIDATE — check cost 30bp |
| CRYPTO breakouts (keltner/bb/donchian h10) | t ~4.5 | OOS_WEAK | 0 rows | No | BACKTEST ONLY — holdout weak |
| CRYPTO R3 BTC-regime breakout | n=329, PF 3.35 | OOS_HOLDS (t 2.24) | 0 rows | No PBO shown | CANDIDATE — backtest only |
| CRYPTO pm_consensus SHORT (audit3) | n=37, PF 5.11 | split-half stable | 0 rows | DSR 0.932 < 0.95 | NOT PROVEN — tiny n |
| FUTURES Fu Multi Trend | n=40, PF 10.28 | none | none | No | TOO SMALL |
| Sheet dip_buy / insider mirror | t 3.08 / 3.09 | none | none | dip fails narrowly; insider passes bar | PAPER WATCH |
| antigravity_review quality_screen_equity / regime_momentum_spy | OOS +14.1% / +12.7% CAGR | OOS positive | none | PBO 0.44-0.50 (near line) | NOT PROMOTABLE — trails buy-and-hold |

## Data-quality flags found

- `strategy_perf_by_class` (MySQL, rebuilt 2026-12-18) shows rows with PF 999 and 100% WR (e.g. `VolumeWeightedMedianZScoreStrategy` n=50, `HoffmanStripTrendStrategy` n=146). These look like ledger-quality artefacts (flat/tiny PnL or bad exits). Do not treat as edges. This matches the earlier audit data-quality warnings (ghost rows, zero-PnL outliers).
- `trading_picks` (MySQL) last 14 days: 91,215 closes, WR 0.84%, PF 0.77, avg -0.0065%. Most rows are TIME_EXIT with near-zero PnL. Treat as a system-ledger health signal only.
- One `inverse_luxalgo_confluence` row shows PF 157 over 103 trades but WR 13.6% and avg +0.023% — small-sample payoff artefact, ignore.
- `backtest_vs_forward` on /audit (247 rows) contains forward-only rows (bt_trades=0); no row currently has both backtest and forward samples >= 20.

## Stale forward rows (Sheet 1 FORWARD tab, 26 rows)

All flagged `OPEN-STALE`: implied mark crossed TP or SL but row is still open. Owner should close them in the trade ledger.

- BTCUSDT SHORT prediction_market_consensus — SL crossed
- DOGEUSDT SHORT prediction_market_consensus — TP crossed
- SNDL SHORT regime_mild_bear — SL crossed
- HD LONG stocks_rsi2_pullback — SL crossed
- HG=F, SI=F, PL=F LONG cot_positioning — SL crossed
- ZW=F LONG cta_commodity_momentum_term — SL crossed
- KC=F LONG commodity_rsi_divergence — TP crossed
- ABBV LONG stocks_ema_golden_cross — SL crossed
- ZC=F LONG cot_positioning — SL crossed
- CL=F SHORT commodity_momentum — TP crossed
- NG=F LONG commodity_momentum — SL crossed
- IEF, AGG, BND, TLH, GOVT, LQD LONG bond_yield_momentum — SL crossed (6 rows)
- META LONG regime_mild_bull — TP crossed
- ZW=F LONG cot_positioning — SL crossed
- ETHUSDT, XRPUSDT, BNBUSDT SHORT and BTCUSDT, SOLUSDT LONG prediction_market_consensus — SL crossed (5 rows)

## What would move a strategy to PROVEN

1. Forward sample n >= 100 on its own registered pod, closed after registration, intrabar-honest fills.
2. Net PF CI lower bound > 1.0 or IR >= 0.5 after 2x cost stress.
3. DSR >= 0.95 vs the trial count for that class; PBO < 0.2; bootstrap ruin P < 0.05.
4. Split-half stable and no single symbol > 60%.
5. Beat the benchmark (not just positive absolute return).

No strategy currently meets 1-5. The carry test is the first to reach step 1 by construction.
