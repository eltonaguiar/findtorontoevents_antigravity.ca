# Strategy Exploration Run — 2026-12-09T01:06:50.852307+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os
# ETFs / equities / forex / crypto
for sym, name in [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
                   ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
                   ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
                   ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
                   ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
                   ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
                   ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')

SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4466 rows
  ETH-USD: 3317 rows
  SOL-USD: 2434 rows
  DOGE-USD: 3317 rows
  CL_F: 6602 rows
  GC_F: 6594 rows
  HG_F: 6598 rows
  NG_F: 6599 rows
  SI_F: 6595 rows
  VIX: 9305 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0387 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3415 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8704 t=  3.38 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2203 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0835 t= -1.02 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=   0.0146 t=   0.1 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15171 mean=  -0.0675 t= -3.89 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6490 mean=   0.0833 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.829   +0.325   -0.120   0.284   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-07)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos monday_long_spy                    is  -0.075% (n=961) -> oos  -0.020% (n=641, cluster t=-0.69) OOS_FAILS
oos month_end_fx_long_7pairs           is  -0.004% (n=1197) -> oos  -0.057% (n=798, cluster t=-2.66) OOS_FAILS
oos tsmom_12_1_etf                     is  +0.689% (n=756) -> oos  +0.503% (n=508, cluster t=1.56) OOS_WEAK
oos tsmom_12_1_bond                    is  +0.036% (n=793) -> oos  +0.124% (n=536, cluster t=0.86) OOS_WEAK
oos tsmom_12_1_fx                      is  -0.103% (n=1127) -> oos  -0.117% (n=759, cluster t=-0.77) OOS_FAILS
oos fx_cs_mom_ccy_space_12_1_top3_bottom3 is  -0.047% (n=840) -> oos  -0.030% (n=564, cluster t=-0.43) OOS_FAILS
oos donchian_55_20_spy                 is  +0.992% (n= 65) -> oos  +1.069% (n= 44, cluster t=1.48) OOS_WEAK
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact written (pbo=0.000, n=219, splits=70)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
STDERR:   FU-08 (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   BH-ES (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   FU-06-V1 (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   FU_GAP_REVERSAL (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   PC_VOL_DIP_BUY (PENNY): class panel IWC exists but the verdict is suppressed (class panel IWC is not loadable on this host)
STDERR:   FU_ES_DONCHIAN (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   FU_NQ_TREND (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   FU_MULTI_TREND (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   FU_ES_TREND (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
STDERR:   FU_CRUDE_MR (FUTURES): class panel ES=F exists but the verdict is suppressed (class panel ES=F is not loadable on this host)
FAILED (exit 1)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106785
  trade_log.csv rows:                    106785
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106785 vs 106785
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99321/99321  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check
  stamp_unknown            30   10.1%

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-08T12:15:39.381322+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| CL_F | 6602 | 2000-08-23 | 2026-12-08 | 1 | ohlc | CL_F_1d.csv |
| GC_F | 6594 | 2000-08-30 | 2026-12-08 | 1 | ohlc | GC_F_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HG_F | 6598 | 2000-08-30 | 2026-12-08 | 1 | ohlc | HG_F_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NG_F | 6599 | 2000-08-30 | 2026-12-08 | 1 | ohlc | NG_F_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SI_F | 6595 | 2000-08-30 | 2026-12-08 | 1 | ohlc | SI_F_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX | 9305 | 1990-01-02 | 2026-12-08 | 1 | ohlc | VIX_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4466 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| DOGE-USD | 3317 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ETH-USD | 3317 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| SOL-USD | 2434 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |

panel newest bar: 2026-12-09
no panel file (284 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16034 mean=  0.6594 t=  9.16
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5909 t=  2.12
  BOND       n= 5975 mean=  0.0538 t=   1.5
  FUTURES    n=24211 mean=  0.0861 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-08T12:15:39.381322+00:00)  |  current: 2026-12-08T12:15:39.381322+00:00
0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T01:22:53.318577+00:00 ---
# Strategy Exploration Run — 2026-12-09T04:00:14.238256+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4466 rows
  ETH-USD: 3317 rows
  SOL-USD: 2434 rows
  DOGE-USD: 3317 rows
  CL_F: 6602 rows
  GC_F: 6594 rows
  HG_F: 6598 rows
  NG_F: 6599 rows
  SI_F: 6595 rows
  VIX: 9305 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6621 rows
  IWC: 5362 rows
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0386 t= -1.84 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.3125 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8724 t=  3.38 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2175 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15171 mean=  -0.0675 t= -3.89 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6490 mean=   0.0832 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.830   +0.325   -0.120   0.285   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact written (pbo=0.000, n=219, splits=70)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106786
  trade_log.csv rows:                    106786
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106786 vs 106786
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99322/99322  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check
  stamp_unknown            30   10.1%

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-08T12:15:39.381322+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 12 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| CL_F | 6602 | 2000-08-23 | 2026-12-08 | 1 | ohlc | CL_F_1d.csv |
| ES_F | 6621 | 2000-09-18 | 2026-12-08 | 1 | ohlc | ES_F_1d.csv |
| GC_F | 6594 | 2000-08-30 | 2026-12-08 | 1 | ohlc | GC_F_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HG_F | 6598 | 2000-08-30 | 2026-12-08 | 1 | ohlc | HG_F_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NG_F | 6599 | 2000-08-30 | 2026-12-08 | 1 | ohlc | NG_F_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SI_F | 6595 | 2000-08-30 | 2026-12-08 | 1 | ohlc | SI_F_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX | 9305 | 1990-01-02 | 2026-12-08 | 1 | ohlc | VIX_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4466 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| DOGE-USD | 3317 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ETH-USD | 3317 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| SOL-USD | 2434 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |

panel newest bar: 2026-12-09
no panel file (284 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6592 t=  9.16
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5906 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24211 mean=   0.086 t=  2.52
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-08T12:15:39.381322+00:00)  |  current: 2026-12-09T04:23:22.879907+00:00
0 closed trade(s) lost, 0 re-dated backwards, 12 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T04:24:25.483650+00:00 ---
# Strategy Exploration Run — 2026-12-09T05:53:03.242746+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4466 rows
  ETH-USD: 3317 rows
  SOL-USD: 2434 rows
  DOGE-USD: 3317 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9305 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6622 rows
  IWC: 5362 rows
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0387 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3163 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8709 t=  3.38 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2183 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0673 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0836 t=  1.48 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.830   +0.325   -0.120   0.285   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact written (pbo=0.000, n=219, splits=70)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106790
  trade_log.csv rows:                    106790
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106790 vs 106790
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99326/99326  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check
  stamp_unknown            30   10.1%

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-08T12:15:39.381322+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 16 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX | 9305 | 1990-01-02 | 2026-12-08 | 1 | ohlc | VIX_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4466 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3317 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3317 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2434 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |

panel newest bar: 2026-12-09
no panel file (284 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6592 t=  9.15
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5906 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24215 mean=  0.0862 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-08T12:15:39.381322+00:00)  |  current: 2026-12-09T06:13:07.398154+00:00
0 closed trade(s) lost, 0 re-dated backwards, 16 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T06:14:00.750633+00:00 ---
# Strategy Exploration Run — 2026-12-09T07:37:11.864443+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9305 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6622 rows
  IWC: 5362 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0387 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3062 t=  2.99 pf=  3.8 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8687 t=  3.38 pf= 1.93 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2174 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0674 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0836 t=  1.48 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.830   +0.325   -0.120   0.285   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106790
  trade_log.csv rows:                    106790
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106790 vs 106790
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99326/99326  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check
  stamp_unknown            30   10.1%

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-08T12:15:39.381322+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 16 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX | 9305 | 1990-01-02 | 2026-12-08 | 1 | ohlc | VIX_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |

panel newest bar: 2026-12-09
no panel file (284 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6592 t=  9.15
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5904 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24215 mean=  0.0862 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-08T12:15:39.381322+00:00)  |  current: 2026-12-09T07:54:14.659395+00:00
0 closed trade(s) lost, 0 re-dated backwards, 16 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T07:55:06.226973+00:00 ---
# Strategy Exploration Run — 2026-12-09T08:17:07.310758+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9305 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6622 rows
  IWC: 5362 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0387 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3226 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8696 t=  3.38 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=    1.216 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0673 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0836 t=  1.48 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.830   +0.325   -0.120   0.285   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106790
  trade_log.csv rows:                    106790
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106790 vs 106790
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99326/99326  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 924fda569dd8da95, trade_log 3db2f0e2885f6f8a

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T07:54:14.659395+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX | 9305 | 1990-01-02 | 2026-12-08 | 1 | ohlc | VIX_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |

panel newest bar: 2026-12-09
no panel file (284 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6592 t=  9.15
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5905 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24215 mean=  0.0862 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T07:54:14.659395+00:00)  |  current: 2026-12-09T08:31:26.348654+00:00
0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T08:32:06.695816+00:00 ---
# Strategy Exploration Run — 2026-12-09T10:15:25.086367+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9306 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6622 rows
  IWC: 5362 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0386 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3314 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8726 t=  3.39 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2195 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0673 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0836 t=  1.48 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.830   +0.325   -0.120   0.285   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106790
  trade_log.csv rows:                    106790
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106790 vs 106790
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99326/99326  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json edea5cb56f1df15d, trade_log 885a04e75597e4cc

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T08:31:26.348654+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |
| VIX | 9306 | 1990-01-02 | 2026-12-09 | 0 | ohlc | VIX_1d.csv |

panel newest bar: 2026-12-09
no panel file (284 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6592 t=  9.16
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5908 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24215 mean=  0.0862 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T08:31:26.348654+00:00)  |  current: 2026-12-09T10:32:28.953076+00:00
0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T10:33:17.133193+00:00 ---
# Strategy Exploration Run — 2026-12-09T11:51:50.479149+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9306 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6622 rows
  IWC: 5362 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
STDERR: Failed to get ticker 'GBPUSD=X' reason: Failed to perform, curl: (28) Connection timed out after 10001 milliseconds. See https://curl.se/libcurl/c/libcurl-errors.html first for more details.
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0387 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.2847 t=  2.99 pf=  3.8 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8712 t=  3.38 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2199 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0674 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0837 t=  1.48 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.830   +0.325   -0.120   0.285   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 218 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 19 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106790
  trade_log.csv rows:                    106790
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106790 vs 106790
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99326/99326  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 83389ebc676f65dd, trade_log e7750d3d2e25a5cd

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T10:32:28.953076+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 679 closed trade(s) lost, 870 re-dated backwards, 790 re-dated forwards (panel advanced), rows BOND_CREDIT_MOMENTUM,BOND_DUAL_MOMENTUM,BOND_DUAL_MOM_ABS,BOND_FOMC_POSTMEETING_DRIFT,BOND_FOMC_RATE_DIRECTION_DRIFT,BOND_YIELD_TREND,CM-02,CR_BTC_DOMINANCE_ROTATION,FU-08,FU_MULTI_TREND,FX-01,FX-05,FX_CARRY_LONG_HIGH_YIELD,FX_TRIANGULAR_RELATIVE_VALUE,OP-10,OPTIONS_VXX_CONTANGO_TREND,PC-01,PC_JANUARY_MICROCAP
  lost     BOND_CREDIT_MOMENTUM - None..None None x1
  lost     BOND_DUAL_MOMENTUM - 2003-10-17..2003-11-28 None x1
  lost     BOND_DUAL_MOMENTUM - 2003-12-16..2004-01-27 None x1
  lost     BOND_DUAL_MOMENTUM - 2004-01-28..2004-03-10 None x1
  lost     BOND_DUAL_MOMENTUM - 2026-06-18..2026-07-30 None x1
  lost     BOND_DUAL_MOM_ABS - None..None None x1
  lost     BOND_FOMC_POSTMEETING_DRIFT - None..None None x1
  lost     BOND_FOMC_RATE_DIRECTION_DRIFT - None..None None x1
  lost     BOND_YIELD_TREND - None..None None x1
  lost     CR_BTC_DOMINANCE_ROTATION - None..None None x1
  re-dated BOND_DUAL_MOMENTUM TLT entry 2011-05-11 -> 2004-03-11, exit 2011-06-22 -> 2004-04-22
  re-dated BOND_DUAL_MOMENTUM TLT entry 2011-06-23 -> 2004-09-20, exit 2011-08-04 -> 2004-11-01
  re-dated BOND_DUAL_MOMENTUM TLT entry 2011-08-05 -> 2004-11-02, exit 2011-09-16 -> 2004-12-14
  re-dated BOND_DUAL_MOMENTUM TLT entry 2011-09-19 -> 2004-12-15, exit 2011-10-31 -> 2005-01-26
  re-dated BOND_DUAL_MOMENTUM TLT entry 2011-11-01 -> 2005-01-27, exit 2011-12-13 -> 2005-03-10
  re-dated CM-02 CL=F entry 2003-05-12 -> 2000-08-23, exit 2003-06-10 -> 2000-09-21
  re-dated CM-02 CL=F entry 2003-05-19 -> 2001-01-22, exit 2003-06-16 -> 2001-02-20
  re-dated CM-02 CL=F entry 2003-05-19 -> 2001-03-05, exit 2003-06-17 -> 2001-04-02
  re-dated CM-02 CL=F entry 2003-05-27 -> 2001-04-09, exit 2003-06-24 -> 2001-05-08
  re-dated CM-02 CL=F entry 2003-08-04 -> 2001-06-25, exit 2003-09-02 -> 2001-07-24
  lost by row: BOND_CREDIT_MOMENTUM x1
  lost by row: BOND_DUAL_MOMENTUM x4
  lost by row: BOND_DUAL_MOM_ABS x1
  lost by row: BOND_FOMC_POSTMEETING_DRIFT x1
  lost by row: BOND_FOMC_RATE_DIRECTION_DRIFT x1
  lost by row: BOND_YIELD_TREND x1
  lost by row: CR_BTC_DOMINANCE_ROTATION x1
  lost by row: FU-08 x56
  lost by row: FU_MULTI_TREND x2
  lost by row: FX-01 x83
  lost by row: FX-05 x3
  lost by row: FX_CARRY_LONG_HIGH_YIELD x1
  lost by row: FX_TRIANGULAR_RELATIVE_VALUE x1
  lost by row: OP-10 x518
  lost by row: OPTIONS_VXX_CONTANGO_TREND x1
  lost by row: PC-01 x3
  lost by row: PC_JANUARY_MICROCAP x1
  re-dated by row: BOND_DUAL_MOMENTUM x94
  re-dated by row: CM-02 x368
  re-dated by row: FU_MULTI_TREND x18
  re-dated by row: FX-05 x390
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |
| VIX | 9306 | 1990-01-02 | 2026-12-09 | 0 | ohlc | VIX_1d.csv |

panel newest bar: 2026-12-09
no panel file (288 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6592 t=  9.15
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5905 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24215 mean=  0.0862 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T10:32:28.953076+00:00)  |  current: 2026-12-09T12:04:17.715006+00:00
679 closed trade(s) lost, 870 re-dated backwards, 790 re-dated forwards (panel advanced)
  lost by row: BOND_CREDIT_MOMENTUM x1, BOND_DUAL_MOMENTUM x4, BOND_DUAL_MOM_ABS x1, BOND_FOMC_POSTMEETING_DRIFT x1, BOND_FOMC_RATE_DIRECTION_DRIFT x1, BOND_YIELD_TREND x1, CR_BTC_DOMINANCE_ROTATION x1, FU-08 x56, FU_MULTI_TREND x2, FX-01 x83, FX-05 x3, FX_CARRY_LONG_HIGH_YIELD x1, FX_TRIANGULAR_RELATIVE_VALUE x1, OP-10 x518, OPTIONS_VXX_CONTANGO_TREND x1, PC-01 x3, PC_JANUARY_MICROCAP x1
  re-dated by row: BOND_DUAL_MOMENTUM x94, CM-02 x368, FU_MULTI_TREND x18, FX-05 x390
  LOST      BOND_CREDIT_MOMENTUM - None..None None x1
  LOST      BOND_DUAL_MOMENTUM - 2003-10-17..2003-11-28 None x1
  LOST      BOND_DUAL_MOMENTUM - 2003-12-16..2004-01-27 None x1
  LOST      BOND_DUAL_MOMENTUM - 2004-01-28..2004-03-10 None x1
  LOST      BOND_DUAL_MOMENTUM - 2026-06-18..2026-07-30 None x1
  LOST      BOND_DUAL_MOM_ABS - None..None None x1
  LOST      BOND_FOMC_POSTMEETING_DRIFT - None..None None x1
  LOST      BOND_FOMC_RATE_DIRECTION_DRIFT - None..None None x1
  LOST      BOND_YIELD_TREND - None..None None x1
  LOST      CR_BTC_DOMINANCE_ROTATION - None..None None x1
  RE-DATED  BOND_DUAL_MOMENTUM TLT entry 2011-05-11 -> 2004-03-11, exit 2011-06-22 -> 2004-04-22
  RE-DATED  BOND_DUAL_MOMENTUM TLT entry 2011-06-23 -> 2004-09-20, exit 2011-08-04 -> 2004-11-01
  RE-DATED  BOND_DUAL_MOMENTUM TLT entry 2011-08-05 -> 2004-11-02, exit 2011-09-16 -> 2004-12-14
  RE-DATED  BOND_DUAL_MOMENTUM TLT entry 2011-09-19 -> 2004-12-15, exit 2011-10-31 -> 2005-01-26
  RE-DATED  BOND_DUAL_MOMENTUM TLT entry 2011-11-01 -> 2005-01-27, exit 2011-12-13 -> 2005-03-10
  RE-DATED  CM-02 CL=F entry 2003-05-12 -> 2000-08-23, exit 2003-06-10 -> 2000-09-21
  RE-DATED  CM-02 CL=F entry 2003-05-19 -> 2001-01-22, exit 2003-06-16 -> 2001-02-20
  RE-DATED  CM-02 CL=F entry 2003-05-19 -> 2001-03-05, exit 2003-06-17 -> 2001-04-02
  RE-DATED  CM-02 CL=F entry 2003-05-27 -> 2001-04-09, exit 2003-06-24 -> 2001-05-08
  RE-DATED  CM-02 CL=F entry 2003-08-04 -> 2001-06-25, exit 2003-09-02 -> 2001-07-24

--- Run complete at 2026-12-09T12:04:54.161318+00:00 ---
# Strategy Exploration Run — 2026-12-09T12:54:45.339313+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9306 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6622 rows
  IWC: 5362 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0386 t= -1.83 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.2873 t=  2.99 pf=  3.8 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8724 t=  3.38 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2171 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0674 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0836 t=  1.48 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.831   +0.326   -0.120   0.286   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
#4: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=3.0x
#5: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=4.0x
#6: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=2.0x tgt=6.0x
#7: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=4.0x
#8: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=5 stop=3.0x tgt=6.0x
#9: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=3.0x
#10: n=   0 mean=---% t=--- pf=--- wr=---%
     sma=20 atr_q=0.3 hold=10 stop=1.5x tgt=4.0x

=== BEST VARIANT ===
Params: {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0}
Stats: n=0 mean=---% t=--- pf=--- wr=---%

Wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/futures_param_sweep.json
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 236, in <module>
STDERR:     "window": f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}",
STDERR:                  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: ValueError: min() arg is an empty sequence
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 226 row(s) compared, 23 pair(s) disclosed (5 identical, 1 near-identical, 6 containment, 11 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106790
  trade_log.csv rows:                    106790
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106790 vs 106790
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99326/99326  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json ae8b8e179c311bd5, trade_log d2cce00be071d76f

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T12:04:17.715006+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 1367 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced), rows BOND_IEF_MR,BOND_TLT_RSI,BOND_TLT_TREND,COMMODITY_USO_RSI2_MR,FU_CRUDE_MR,FU_ES_DONCHIAN,FU_ES_TREND,FU_NQ_TREND
  lost     BOND_IEF_MR - 2003-10-21..2003-10-28 None x1
  lost     BOND_IEF_MR - 2003-12-18..2003-12-26 None x1
  lost     BOND_IEF_MR - 2004-01-14..2004-01-22 None x1
  lost     BOND_IEF_MR - 2004-01-23..2004-01-30 None x1
  lost     BOND_IEF_MR - 2004-02-19..2004-02-26 None x1
  lost     BOND_TLT_RSI - 2003-10-20..2003-10-27 None x1
  lost     BOND_TLT_RSI - 2004-04-02..2004-04-12 None x1
  lost     BOND_TLT_RSI - 2004-04-13..2004-04-20 None x1
  lost     BOND_TLT_RSI - 2004-04-21..2004-04-28 None x1
  lost     BOND_TLT_RSI - 2004-04-29..2004-05-06 None x1
  lost by row: BOND_IEF_MR x394
  lost by row: BOND_TLT_RSI x160
  lost by row: BOND_TLT_TREND x21
  lost by row: COMMODITY_USO_RSI2_MR x1
  lost by row: FU_CRUDE_MR x390
  lost by row: FU_ES_DONCHIAN x376
  lost by row: FU_ES_TREND x11
  lost by row: FU_NQ_TREND x14
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |
| VIX | 9306 | 1990-01-02 | 2026-12-09 | 0 | ohlc | VIX_1d.csv |

panel newest bar: 2026-12-09
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6592 t=  9.16
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5905 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24215 mean=  0.0862 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T12:04:17.715006+00:00)  |  current: 2026-12-09T13:11:45.596529+00:00
1367 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced)
  lost by row: BOND_IEF_MR x394, BOND_TLT_RSI x160, BOND_TLT_TREND x21, COMMODITY_USO_RSI2_MR x1, FU_CRUDE_MR x390, FU_ES_DONCHIAN x376, FU_ES_TREND x11, FU_NQ_TREND x14
  LOST      BOND_IEF_MR - 2003-10-21..2003-10-28 None x1
  LOST      BOND_IEF_MR - 2003-12-18..2003-12-26 None x1
  LOST      BOND_IEF_MR - 2004-01-14..2004-01-22 None x1
  LOST      BOND_IEF_MR - 2004-01-23..2004-01-30 None x1
  LOST      BOND_IEF_MR - 2004-02-19..2004-02-26 None x1
  LOST      BOND_TLT_RSI - 2003-10-20..2003-10-27 None x1
  LOST      BOND_TLT_RSI - 2004-04-02..2004-04-12 None x1
  LOST      BOND_TLT_RSI - 2004-04-13..2004-04-20 None x1
  LOST      BOND_TLT_RSI - 2004-04-21..2004-04-28 None x1
  LOST      BOND_TLT_RSI - 2004-04-29..2004-05-06 None x1

--- Run complete at 2026-12-09T13:12:34.525747+00:00 ---
# Strategy Exploration Run — 2026-12-09T13:59:24.925743+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8523 rows
  QQQ: 6981 rows
  IWM: 6673 rows
  GLD: 5548 rows
  TLT: 6130 rows
  HYG: 4948 rows
  LQD: 6130 rows
  IEF: 6130 rows
  SHY: 6130 rows
  AAPL: 11590 rows
  MSFT: 10264 rows
  NVDA: 7013 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9306 rows
  VIX3M: 5132 rows
  VXX: 2230 rows
  SPX: 24851 rows
  ES_F: 6622 rows
  IWC: 5362 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0384 t= -1.83 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.3137 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8773 t=   3.4 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2149 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0155 t=  0.11 pf= 1.02 wr= 52.0
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0673 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0836 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.287   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
Testing 144 parameter combinations across 4 symbols...
Cache dir: /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll (exists=False)
Loaded symbols: []
SKIP: no futures series under /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll with more than 250 bars; leaving research/theory_lab/futures_param_sweep.json and the FU-06-V1 submission untouched. The scheduled workflow fetches data/cache/hub_scan/<SYM>_F_1d.csv, not this cache.
OK (exit 0)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-08)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 226 row(s) compared, 23 pair(s) disclosed (5 identical, 1 near-identical, 6 containment, 11 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106790
  trade_log.csv rows:                    106790
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106790 vs 106790
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99326/99326  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 5f110bd9dc2c47be, trade_log d1aeb4d994c2c47f

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T13:11:45.596529+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11590 | 1980-12-12 | 2026-12-08 | 1 | ohlc | AAPL_1d.csv |
| GLD | 5548 | 2004-11-18 | 2026-12-08 | 1 | ohlc | GLD_1d.csv |
| HYG | 4948 | 2007-04-11 | 2026-12-08 | 1 | ohlc | HYG_1d.csv |
| IEF | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | IEF_1d.csv |
| IWC | 5362 | 2005-08-16 | 2026-12-08 | 1 | ohlc | IWC_1d.csv |
| IWM | 6673 | 2000-05-26 | 2026-12-08 | 1 | ohlc | IWM_1d.csv |
| LQD | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | LQD_1d.csv |
| MSFT | 10264 | 1986-03-13 | 2026-12-08 | 1 | ohlc | MSFT_1d.csv |
| NVDA | 7013 | 1999-01-22 | 2026-12-08 | 1 | ohlc | NVDA_1d.csv |
| QQQ | 6981 | 1999-03-10 | 2026-12-08 | 1 | ohlc | QQQ_1d.csv |
| SHY | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | SHY_1d.csv |
| SPX | 24851 | 1928-01-03 | 2026-12-08 | 1 | ohlc | SPX_1d.csv |
| SPY | 8523 | 1993-01-29 | 2026-12-08 | 1 | ohlc | SPY_1d.csv |
| TLT | 6130 | 2002-07-30 | 2026-12-08 | 1 | ohlc | TLT_1d.csv |
| VIX3M | 5132 | 2006-07-17 | 2026-12-08 | 1 | ohlc | VIX3M_1d.csv |
| VXX | 2230 | 2018-01-25 | 2026-12-08 | 1 | ohlc | VXX_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |
| VIX | 9306 | 1990-01-02 | 2026-12-09 | 0 | ohlc | VIX_1d.csv |

panel newest bar: 2026-12-09
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13178 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6593 t=  9.16
  FOREX      n=19483 mean=  -0.016 t= -0.57
  COMMODITY  n= 4241 mean=  0.5907 t=  2.11
  BOND       n= 5975 mean=  0.0537 t=   1.5
  FUTURES    n=24215 mean=  0.0863 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T13:11:45.596529+00:00)  |  current: 2026-12-09T14:16:30.748758+00:00
0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T14:17:18.788189+00:00 ---
# Strategy Exploration Run — 2026-12-09T17:46:42.125661+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8524 rows
  QQQ: 6982 rows
  IWM: 6674 rows
  GLD: 5549 rows
  TLT: 6131 rows
  HYG: 4949 rows
  LQD: 6131 rows
  IEF: 6131 rows
  SHY: 6131 rows
  AAPL: 11591 rows
  MSFT: 10265 rows
  NVDA: 7014 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9306 rows
  VIX3M: 5133 rows
  VXX: 2231 rows
  SPX: 24852 rows
  ES_F: 6622 rows
  IWC: 5363 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0385 t= -1.83 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.4297 t=  3.01 pf= 3.83 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8793 t=   3.4 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2204 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0132 t=  0.09 pf= 1.01 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0672 t= -3.87 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0835 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.286   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
Testing 144 parameter combinations across 4 symbols...
Cache dir: /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll (exists=False)
Loaded symbols: []
SKIP: no futures series under /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll with more than 250 bars; leaving research/theory_lab/futures_param_sweep.json and the FU-06-V1 submission untouched. The scheduled workflow fetches data/cache/hub_scan/<SYM>_F_1d.csv, not this cache.
OK (exit 0)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-09)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
price-derive: panel dir /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/hub_scan exists=True files=42
price-derive: E1-MIMO unpriced=169 reason=skipped:nopanel:BIL=8,nopanel:GLD+BIL=3,nopanel:GLD+IEF=9,nopanel:GLD+QQQ=23,nopanel:GLD+SPY=8,nopanel:IEF+BIL=1,nopanel:IEF+GLD=2,nopanel:IEF+QQQ=2,nopanel:QQQ+GLD=12,nopanel:QQQ+IEF=2,nopanel:QQQ+SPY=81,nopanel:SPY+GLD=1,nopanel:SPY+IEF=1,nopanel:SPY+QQQ=14; below_min:2
price-derive: BOND_RATE_ANTICIPATION unpriced=156 reason=skipped:nosym=156; below_min:0
price-derive: BOND_CREDIT_MOMENTUM unpriced=254 reason=skipped:nobars_or_nogross=254; below_min:0
price-derive: BOND_AGGREGATE_CREDIT_MOMENTUM unpriced=125 reason=skipped:legs=125; below_min:0
price-derive: BOND_TIPS_BREAKEVEN_MOMENTUM unpriced=195 reason=skipped:legs=195; below_min:0
price-derive: COMMODITY_USO_RSI2_MR unpriced=254 reason=skipped:nopanel:USO=254; below_min:0
price-derive: HERMES-CRYPTO-ALT-CROSS-MOM unpriced=361 reason=skipped:legs=361; below_min:0
price-derive: FOREX_ZSCORE_REVERSION unpriced=244 reason=skipped:nobars_or_nogross=244; below_min:0
price-derive: OPTIONS_VXX_CONTANGO_TREND unpriced=136 reason=skipped:nobars_or_nogross=136; below_min:0
price-derive: FX_CARRY_LONG_HIGH_YIELD unpriced=414 reason=skipped:nobars_or_nogross=207,nopanel:USDCHF=X=207; below_min:0
price-derive: CR_BTC_DOMINANCE_ROTATION unpriced=335 reason=skipped:nopanel:ETH=335; below_min:0
price-derive: CH-A2 unpriced=1602 reason=ambiguous_tie:open_to_close~adj_open
price-derive: E1-MIMO unpriced=169 reason=skipped:nopanel:BIL=8,nopanel:GLD+BIL=3,nopanel:GLD+IEF=9,nopanel:GLD+QQQ=23,nopanel:GLD+SPY=8,nopanel:IEF+BIL=1,nopanel:IEF+GLD=2,nopanel:IEF+QQQ=2,nopanel:QQQ+GLD=12,nopanel:QQQ+IEF=2,nopanel:QQQ+SPY=81,nopanel:SPY+GLD=1,nopanel:SPY+IEF=1,nopanel:SPY+QQQ=14; below_min:2
price-derive: BOND_RATE_ANTICIPATION unpriced=156 reason=skipped:nosym=156; below_min:0
price-derive: BOND_CREDIT_MOMENTUM unpriced=254 reason=skipped:nobars_or_nogross=254; below_min:0
price-derive: BOND_AGGREGATE_CREDIT_MOMENTUM unpriced=125 reason=skipped:legs=125; below_min:0
price-derive: BOND_TIPS_BREAKEVEN_MOMENTUM unpriced=195 reason=skipped:legs=195; below_min:0
price-derive: COMMODITY_USO_RSI2_MR unpriced=254 reason=skipped:nopanel:USO=254; below_min:0
price-derive: HERMES-CRYPTO-ALT-CROSS-MOM unpriced=361 reason=skipped:legs=361; below_min:0
price-derive: FOREX_ZSCORE_REVERSION unpriced=244 reason=skipped:nobars_or_nogross=244; below_min:0
price-derive: OPTIONS_VXX_CONTANGO_TREND unpriced=136 reason=skipped:nobars_or_nogross=136; below_min:0
price-derive: FX_CARRY_LONG_HIGH_YIELD unpriced=414 reason=skipped:nobars_or_nogross=207,nopanel:USDCHF=X=207; below_min:0
price-derive: CR_BTC_DOMINANCE_ROTATION unpriced=335 reason=skipped:nopanel:ETH=335; below_min:0
price-derive: CH-A2 unpriced=1602 reason=ambiguous_tie:open_to_close~adj_open
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 226 row(s) compared, 23 pair(s) disclosed (5 identical, 1 near-identical, 6 containment, 11 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106791
  trade_log.csv rows:                    106791
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106791 vs 106791
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99327/99327  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 9499123e902f29ab, trade_log 967fd258ddea2ee4

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T14:16:30.748758+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 1 re-dated backwards, 5 re-dated forwards (panel advanced), rows EQ-08
  re-dated EQ-08 SPY entry 2026-11-27 -> 2026-11-27, exit 2026-12-08 -> 2026-12-07
  re-dated by row: EQ-08 x1
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11591 | 1980-12-12 | 2026-12-09 | 0 | ohlc | AAPL_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| GLD | 5549 | 2004-11-18 | 2026-12-09 | 0 | ohlc | GLD_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| HYG | 4949 | 2007-04-11 | 2026-12-09 | 0 | ohlc | HYG_1d.csv |
| IEF | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | IEF_1d.csv |
| IWC | 5363 | 2005-08-16 | 2026-12-09 | 0 | ohlc | IWC_1d.csv |
| IWM | 6674 | 2000-05-26 | 2026-12-09 | 0 | ohlc | IWM_1d.csv |
| LQD | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | LQD_1d.csv |
| MSFT | 10265 | 1986-03-13 | 2026-12-09 | 0 | ohlc | MSFT_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| NVDA | 7014 | 1999-01-22 | 2026-12-09 | 0 | ohlc | NVDA_1d.csv |
| QQQ | 6982 | 1999-03-10 | 2026-12-09 | 0 | ohlc | QQQ_1d.csv |
| SHY | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | SHY_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| SPX | 24852 | 1928-01-03 | 2026-12-09 | 0 | ohlc | SPX_1d.csv |
| SPY | 8524 | 1993-01-29 | 2026-12-09 | 0 | ohlc | SPY_1d.csv |
| TLT | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | TLT_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |
| VIX | 9306 | 1990-01-02 | 2026-12-09 | 0 | ohlc | VIX_1d.csv |
| VIX3M | 5133 | 2006-07-17 | 2026-12-09 | 0 | ohlc | VIX3M_1d.csv |
| VXX | 2231 | 2018-01-25 | 2026-12-09 | 0 | ohlc | VXX_1d.csv |

panel newest bar: 2026-12-09
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13179 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6594 t=  9.16
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5918 t=  2.12
  BOND       n= 5975 mean=  0.0536 t=  1.49
  FUTURES    n=24215 mean=  0.0863 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T14:16:30.748758+00:00)  |  current: 2026-12-09T18:04:02.057331+00:00
0 closed trade(s) lost, 1 re-dated backwards, 5 re-dated forwards (panel advanced)
  re-dated by row: EQ-08 x1
  RE-DATED  EQ-08 SPY entry 2026-11-27 -> 2026-11-27, exit 2026-12-08 -> 2026-12-07

--- Run complete at 2026-12-09T18:04:57.352061+00:00 ---
# Strategy Exploration Run — 2026-12-09T18:10:08.857802+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8524 rows
  QQQ: 6982 rows
  IWM: 6674 rows
  GLD: 5549 rows
  TLT: 6131 rows
  HYG: 4949 rows
  LQD: 6131 rows
  IEF: 6131 rows
  SHY: 6131 rows
  AAPL: 11591 rows
  MSFT: 10265 rows
  NVDA: 7014 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9306 rows
  VIX3M: 5133 rows
  VXX: 2231 rows
  SPX: 24852 rows
  ES_F: 6622 rows
  IWC: 5363 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0385 t= -1.83 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.4398 t=  3.01 pf= 3.83 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8796 t=   3.4 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2193 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0849 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0132 t=  0.09 pf= 1.01 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0671 t= -3.87 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0835 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.286   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
Testing 144 parameter combinations across 4 symbols...
Cache dir: /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll (exists=False)
Loaded symbols: []
SKIP: no futures series under /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll with more than 250 bars; leaving research/theory_lab/futures_param_sweep.json and the FU-06-V1 submission untouched. The scheduled workflow fetches data/cache/hub_scan/<SYM>_F_1d.csv, not this cache.
OK (exit 0)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-09)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
price-derive: panel dir /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/hub_scan exists=True files=42
price-derive: E1-MIMO unpriced=169 reason=skipped:nopanel:BIL=8,nopanel:GLD+BIL=3,nopanel:GLD+IEF=9,nopanel:GLD+QQQ=23,nopanel:GLD+SPY=8,nopanel:IEF+BIL=1,nopanel:IEF+GLD=2,nopanel:IEF+QQQ=2,nopanel:QQQ+GLD=12,nopanel:QQQ+IEF=2,nopanel:QQQ+SPY=81,nopanel:SPY+GLD=1,nopanel:SPY+IEF=1,nopanel:SPY+QQQ=14; below_min:2
price-derive: BOND_RATE_ANTICIPATION unpriced=156 reason=skipped:nosym=156; below_min:0
price-derive: BOND_CREDIT_MOMENTUM unpriced=254 reason=skipped:nobars_or_nogross=254; below_min:0
price-derive: BOND_AGGREGATE_CREDIT_MOMENTUM unpriced=125 reason=skipped:legs=125; below_min:0
price-derive: BOND_TIPS_BREAKEVEN_MOMENTUM unpriced=195 reason=skipped:legs=195; below_min:0
price-derive: COMMODITY_USO_RSI2_MR unpriced=254 reason=skipped:nopanel:USO=254; below_min:0
price-derive: HERMES-CRYPTO-ALT-CROSS-MOM unpriced=361 reason=skipped:legs=361; below_min:0
price-derive: FOREX_ZSCORE_REVERSION unpriced=244 reason=skipped:nobars_or_nogross=244; below_min:0
price-derive: OPTIONS_VXX_CONTANGO_TREND unpriced=136 reason=skipped:nobars_or_nogross=136; below_min:0
price-derive: FX_CARRY_LONG_HIGH_YIELD unpriced=414 reason=skipped:nobars_or_nogross=207,nopanel:USDCHF=X=207; below_min:0
price-derive: CR_BTC_DOMINANCE_ROTATION unpriced=335 reason=skipped:nopanel:ETH=335; below_min:0
price-derive: CH-A2 unpriced=1602 reason=ambiguous_tie:open_to_close~adj_open
price-derive: E1-MIMO unpriced=169 reason=skipped:nopanel:BIL=8,nopanel:GLD+BIL=3,nopanel:GLD+IEF=9,nopanel:GLD+QQQ=23,nopanel:GLD+SPY=8,nopanel:IEF+BIL=1,nopanel:IEF+GLD=2,nopanel:IEF+QQQ=2,nopanel:QQQ+GLD=12,nopanel:QQQ+IEF=2,nopanel:QQQ+SPY=81,nopanel:SPY+GLD=1,nopanel:SPY+IEF=1,nopanel:SPY+QQQ=14; below_min:2
price-derive: BOND_RATE_ANTICIPATION unpriced=156 reason=skipped:nosym=156; below_min:0
price-derive: BOND_CREDIT_MOMENTUM unpriced=254 reason=skipped:nobars_or_nogross=254; below_min:0
price-derive: BOND_AGGREGATE_CREDIT_MOMENTUM unpriced=125 reason=skipped:legs=125; below_min:0
price-derive: BOND_TIPS_BREAKEVEN_MOMENTUM unpriced=195 reason=skipped:legs=195; below_min:0
price-derive: COMMODITY_USO_RSI2_MR unpriced=254 reason=skipped:nopanel:USO=254; below_min:0
price-derive: HERMES-CRYPTO-ALT-CROSS-MOM unpriced=361 reason=skipped:legs=361; below_min:0
price-derive: FOREX_ZSCORE_REVERSION unpriced=244 reason=skipped:nobars_or_nogross=244; below_min:0
price-derive: OPTIONS_VXX_CONTANGO_TREND unpriced=136 reason=skipped:nobars_or_nogross=136; below_min:0
price-derive: FX_CARRY_LONG_HIGH_YIELD unpriced=414 reason=skipped:nobars_or_nogross=207,nopanel:USDCHF=X=207; below_min:0
price-derive: CR_BTC_DOMINANCE_ROTATION unpriced=335 reason=skipped:nopanel:ETH=335; below_min:0
price-derive: CH-A2 unpriced=1602 reason=ambiguous_tie:open_to_close~adj_open
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 226 row(s) compared, 23 pair(s) disclosed (5 identical, 1 near-identical, 6 containment, 11 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106791
  trade_log.csv rows:                    106791
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106791 vs 106791
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99327/99327  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 159d1fc9c8fd256f, trade_log d1448e8231b87896

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T18:04:02.057331+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11591 | 1980-12-12 | 2026-12-09 | 0 | ohlc | AAPL_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| GLD | 5549 | 2004-11-18 | 2026-12-09 | 0 | ohlc | GLD_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| HYG | 4949 | 2007-04-11 | 2026-12-09 | 0 | ohlc | HYG_1d.csv |
| IEF | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | IEF_1d.csv |
| IWC | 5363 | 2005-08-16 | 2026-12-09 | 0 | ohlc | IWC_1d.csv |
| IWM | 6674 | 2000-05-26 | 2026-12-09 | 0 | ohlc | IWM_1d.csv |
| LQD | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | LQD_1d.csv |
| MSFT | 10265 | 1986-03-13 | 2026-12-09 | 0 | ohlc | MSFT_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| NVDA | 7014 | 1999-01-22 | 2026-12-09 | 0 | ohlc | NVDA_1d.csv |
| QQQ | 6982 | 1999-03-10 | 2026-12-09 | 0 | ohlc | QQQ_1d.csv |
| SHY | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | SHY_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| SPX | 24852 | 1928-01-03 | 2026-12-09 | 0 | ohlc | SPX_1d.csv |
| SPY | 8524 | 1993-01-29 | 2026-12-09 | 0 | ohlc | SPY_1d.csv |
| TLT | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | TLT_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |
| VIX | 9306 | 1990-01-02 | 2026-12-09 | 0 | ohlc | VIX_1d.csv |
| VIX3M | 5133 | 2006-07-17 | 2026-12-09 | 0 | ohlc | VIX3M_1d.csv |
| VXX | 2231 | 2018-01-25 | 2026-12-09 | 0 | ohlc | VXX_1d.csv |

panel newest bar: 2026-12-09
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13179 mean=  1.2794 t= 10.73
  ETF        n=16035 mean=  0.6593 t=  9.16
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5918 t=  2.12
  BOND       n= 5975 mean=  0.0536 t=  1.49
  FUTURES    n=24215 mean=  0.0863 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T18:04:02.057331+00:00)  |  current: 2026-12-09T18:31:19.915618+00:00
0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T18:32:15.241412+00:00 ---
# Strategy Exploration Run — 2026-12-09T18:46:37.939778+00:00

## 1. Refreshing cached data
--- yfinance refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import yfinance as yf, urllib.request, csv, os, json
# ETFs / equities / forex / crypto
_pairs = [('SPY','SPY'),('QQQ','QQQ'),('IWM','IWM'),('GLD','GLD'),('TLT','TLT'),
          ('HYG','HYG'),('LQD','LQD'),('IEF','IEF'),('SHY','SHY'),
          ('AAPL','AAPL'),('MSFT','MSFT'),('NVDA','NVDA'),
          ('EURUSD=X','EURUSD=X'),('GBPUSD=X','GBPUSD=X'),('USDJPY=X','USDJPY=X'),('AUDUSD=X','AUDUSD=X'),
          ('BTC-USD','BTC-USD'),('ETH-USD','ETH-USD'),('SOL-USD','SOL-USD'),('DOGE-USD','DOGE-USD'),
          ('CL=F','CL_F'),('GC=F','GC_F'),('HG=F','HG_F'),('NG=F','NG_F'),('SI=F','SI_F'),
          ('^VIX','VIX'),('^VIX3M','VIX3M'),('VXX','VXX'),('^GSPC','SPX')]
# Every buy-and-hold series DECLARED in tools/class_benchmarks.json must be fetched here,
# because tools/strategy_hub.py's class_benchmark_gate is fail-closed: an unloadable class
# panel makes the regen exit 1 BEFORE writing the hub. 2026-12-08T12:15Z..2026-12-09T01:23Z
# ES=F (FUTURES) and IWC (PENNY) were declared in the map but absent from this hand-written
# list, so every scheduled regen failed, no hub was written, and the gates above read the
# unchanged file as canonical - the published board froze for 13h while runs reported success.
# Derive the remainder from the map so a new class can never be added without its panel.
_have = set(_s for _s, _n in _pairs)
try:
    with open('tools/class_benchmarks.json', encoding='utf-8') as _fh:
        _cbmap = json.load(_fh)
    for _cls, _v in (_cbmap.get('classes') or {}).items():
        _sym = _v.get('series')
        if not _sym or _sym in _have:
            continue
        _panel = str(_v.get('panel') or ('%s_1d.csv' % _sym)).replace('_1d.csv', '')
        _pairs.append((_sym, _panel))
        _have.add(_sym)
        print('  class panel added from map: %s -> %s_1d.csv' % (_cls, _panel))
except Exception as _e:
    print('  class_benchmarks.json unreadable: %s' % _e)
for sym, name in _pairs:
    try:
        d = yf.download(sym, period='max', interval='1d', progress=False, auto_adjust=False)
        if d is not None and len(d):
            d = d.reset_index()
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            d = d.rename(columns={'Date':'Date','Open':'open','High':'high','Low':'low','Close':'close','Volume':'volume'})
            d.to_csv(f'data/cache/hub_scan/{name}_1d.csv', index=False)
            print(f'  {name}: {len(d)} rows')
    except Exception as e:
        print(f'  {name} FAILED: {e}')
# Record the PRICE BASIS once, here, because every benchmark figure downstream is
# measured on it. auto_adjust=False = price-only closes (dividends excluded). A
# dividend-adjusted (auto_adjust=True) panel compounds dividends into the price and
# annualises a dividend payer ~1-3 pp/yr higher; on 2026-12-09 the IWC panel was the
# one adjusted panel among seven, which moved PC-09's baseline from 10.7 to 9.41 and
# made every regen fail the anchor gate (the published hub froze 13h). Publishing the
# basis with the panels lets tools/strategy_hub.py stamp it into the hub and stops the
# next silent basis change.
try:
    import json as _json, datetime as _dt
    with open('data/cache/hub_scan/PANEL_BASIS.json', 'w', encoding='utf-8') as _bfh:
        _json.dump({'basis': 'price_only_close', 'auto_adjust': False,
                    'adjusted': False,
                    'note': ('Dividends excluded. Every class panel and every strategy return '
                             'is measured on this basis; a total-return panel is a different basis '
                             'and changes a dividend payer annualised baseline by roughly its yield.'),
                    'fetched_at': _dt.datetime.now(_dt.timezone.utc).isoformat()}, _bfh, indent=2)
    print('  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json')
except Exception as _e:
    print(f'  PANEL_BASIS write FAILED: {_e}')

class panel added from map: FUTURES -> ES_F_1d.csv
  class panel added from map: PENNY -> IWC_1d.csv
  SPY: 8524 rows
  QQQ: 6982 rows
  IWM: 6674 rows
  GLD: 5549 rows
  TLT: 6131 rows
  HYG: 4949 rows
  LQD: 6131 rows
  IEF: 6131 rows
  SHY: 6131 rows
  AAPL: 11591 rows
  MSFT: 10265 rows
  NVDA: 7014 rows
  EURUSD=X: 5974 rows
  GBPUSD=X: 5986 rows
  USDJPY=X: 7808 rows
  AUDUSD=X: 5350 rows
  BTC-USD: 4467 rows
  ETH-USD: 3318 rows
  SOL-USD: 2435 rows
  DOGE-USD: 3318 rows
  CL_F: 6603 rows
  GC_F: 6595 rows
  HG_F: 6599 rows
  NG_F: 6600 rows
  SI_F: 6596 rows
  VIX: 9306 rows
  VIX3M: 5133 rows
  VXX: 2231 rows
  SPX: 24852 rows
  ES_F: 6622 rows
  IWC: 5363 rows
  panel basis: price_only_close (auto_adjust=False) -> data/cache/hub_scan/PANEL_BASIS.json
OK (exit 0)
--- FRED refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, os
os.makedirs('data/cache/fred', exist_ok=True)
for s in ['DGS2','DGS5','DGS10','T10YIE','T10Y2Y','DFII10','DFF']:
    try:
        urllib.request.urlretrieve(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}', f'data/cache/fred/{s}.csv')
        print(f'  {s}: OK')
    except Exception as e:
        print(f'  {s} FAILED: {e}')

DGS2: OK
  DGS5: OK
  DGS10: OK
  T10YIE: OK
  T10Y2Y: OK
  DFII10: OK
  DFF: OK
OK (exit 0)
--- Binance funding refresh ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 -c 
import urllib.request, json, os
os.makedirs('data/cache/funding', exist_ok=True)
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    url = f'https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}&limit=1000'
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
        with open(f'data/cache/funding/{sym}_funding.json', 'w') as f:
            json.dump(data, f)
        print(f'  {sym}: {len(data)} prints')
    except Exception as e:
        print(f'  {sym} FAILED: {e}')

BTCUSDT FAILED: HTTP Error 451: 
  ETHUSDT FAILED: HTTP Error 451: 
  SOLUSDT FAILED: HTTP Error 451:
OK (exit 0)

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1645 mean=  -0.0385 t= -1.83 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.4272 t=  3.01 pf= 3.83 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8795 t=   3.4 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2197 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0853 t= -1.04 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 350 mean=   0.0136 t=   0.1 pf= 1.01 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15174 mean=  -0.0672 t= -3.87 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6491 mean=   0.0835 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  CR-08  BLOCKED_ON_DATA ValueError: Binance funding prints / spot klines unavailable
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
7 rules emitted
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
minervini_trend_template   COMMODITY    860   +0.703   +0.295   -0.085   0.346   True WEAK        
engulfing_bull             EQUITY      1023   +0.436   +0.108   -0.170   0.331   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.286   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-CREDIT-SPREAD-V2 bond_credit_spread_mean_ gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     KYT-01     keltner_up_h10           gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HRV-OPT-1  short_VXX_contango_vixfa gates=7
  PENNY      PC-09      January microcap effect  gates=7

0 cell(s) reached CANDIDATE or better out of 173 tested (n_trials=658)
wrote research/theory_lab/explore_ledger.json
OK (exit 0)

## 4. Parameter sweeps on strong families
--- etf_momentum_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_sweep.py
63 variants, 63 with n>=30

=== TOP 12 (n>=30, by t) ===
# 1 top3_mom126_skip21_hold42    n= 765 mean= +1.7469% t=  6.89 pf= 1.94 wr= 63.1%
# 2 top3_mom231_skip0_hold42     n= 753 mean= +1.6425% t=  6.49 pf= 1.87 wr= 62.9%
# 3 top3_mom126_skip0_hold42     n= 768 mean= +1.6283% t=  6.33 pf= 1.84 wr= 62.1%
# 4 top3_mom231_skip21_hold42    n= 750 mean= +1.5965% t=  6.33 pf= 1.84 wr= 62.8%
# 5 top3_mom63_skip0_hold42      n= 777 mean= +1.5600% t=  6.30 pf= 1.83 wr= 62.8%
# 6 top3_mom63_skip21_hold42     n= 774 mean= +1.5608% t=  6.26 pf= 1.83 wr= 62.9%
# 7 top2_mom231_skip21_hold42    n= 500 mean= +1.6314% t=  5.53 pf= 1.91 wr= 62.2%
# 8 top2_mom231_skip0_hold42     n= 502 mean= +1.5718% t=  5.21 pf= 1.83 wr= 61.8%
# 9 top2_mom63_skip21_hold42     n= 516 mean= +1.4923% t=  4.89 pf= 1.78 wr= 61.4%
#10 top2_mom126_skip0_hold42     n= 512 mean= +1.5131% t=  4.79 pf= 1.76 wr= 61.3%
#11 top2_mom63_skip0_hold42      n= 518 mean= +1.3691% t=  4.63 pf= 1.73 wr= 61.0%
#12 top2_mom126_skip21_hold42    n= 510 mean= +1.4562% t=  4.60 pf= 1.72 wr= 60.0%

wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_sweep.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_etf_sweep.json
OK (exit 0)
--- futures_param_sweep.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/futures_param_sweep.py
Testing 144 parameter combinations across 4 symbols...
Cache dir: /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll (exists=False)
Loaded symbols: []
SKIP: no futures series under /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/futures_roll with more than 250 bars; leaving research/theory_lab/futures_param_sweep.json and the FU-06-V1 submission untouched. The scheduled workflow fetches data/cache/hub_scan/<SYM>_F_1d.csv, not this cache.
OK (exit 0)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
variant          top3_mom126_skip21_hold42
in-sample        n=765 mean=+1.7469% t=6.89 pf=1.94
split-half       t1=3.4 (n=382)  t2=6.54 (n=383)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1347% t=0.59 (n=765)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-09)
deflated t       4.01  (after 63 variants)
VERDICT          DRAWDOWN_MITIGATION
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/etf_momentum_validation.json
OK (exit 0)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
price-derive: panel dir /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/data/cache/hub_scan exists=True files=42
price-derive: E1-MIMO unpriced=169 reason=skipped:nopanel:BIL=8,nopanel:GLD+BIL=3,nopanel:GLD+IEF=9,nopanel:GLD+QQQ=23,nopanel:GLD+SPY=8,nopanel:IEF+BIL=1,nopanel:IEF+GLD=2,nopanel:IEF+QQQ=2,nopanel:QQQ+GLD=12,nopanel:QQQ+IEF=2,nopanel:QQQ+SPY=81,nopanel:SPY+GLD=1,nopanel:SPY+IEF=1,nopanel:SPY+QQQ=14; below_min:2
price-derive: BOND_RATE_ANTICIPATION unpriced=156 reason=skipped:nosym=156; below_min:0
price-derive: BOND_CREDIT_MOMENTUM unpriced=254 reason=skipped:nobars_or_nogross=254; below_min:0
price-derive: BOND_AGGREGATE_CREDIT_MOMENTUM unpriced=125 reason=skipped:legs=125; below_min:0
price-derive: BOND_TIPS_BREAKEVEN_MOMENTUM unpriced=195 reason=skipped:legs=195; below_min:0
price-derive: COMMODITY_USO_RSI2_MR unpriced=254 reason=skipped:nopanel:USO=254; below_min:0
price-derive: HERMES-CRYPTO-ALT-CROSS-MOM unpriced=361 reason=skipped:legs=361; below_min:0
price-derive: FOREX_ZSCORE_REVERSION unpriced=244 reason=skipped:nobars_or_nogross=244; below_min:0
price-derive: OPTIONS_VXX_CONTANGO_TREND unpriced=136 reason=skipped:nobars_or_nogross=136; below_min:0
price-derive: FX_CARRY_LONG_HIGH_YIELD unpriced=414 reason=skipped:nobars_or_nogross=207,nopanel:USDCHF=X=207; below_min:0
price-derive: CR_BTC_DOMINANCE_ROTATION unpriced=335 reason=skipped:nopanel:ETH=335; below_min:0
price-derive: CH-A2 unpriced=1602 reason=ambiguous_tie:open_to_close~adj_open
price-derive: E1-MIMO unpriced=169 reason=skipped:nopanel:BIL=8,nopanel:GLD+BIL=3,nopanel:GLD+IEF=9,nopanel:GLD+QQQ=23,nopanel:GLD+SPY=8,nopanel:IEF+BIL=1,nopanel:IEF+GLD=2,nopanel:IEF+QQQ=2,nopanel:QQQ+GLD=12,nopanel:QQQ+IEF=2,nopanel:QQQ+SPY=81,nopanel:SPY+GLD=1,nopanel:SPY+IEF=1,nopanel:SPY+QQQ=14; below_min:2
price-derive: BOND_RATE_ANTICIPATION unpriced=156 reason=skipped:nosym=156; below_min:0
price-derive: BOND_CREDIT_MOMENTUM unpriced=254 reason=skipped:nobars_or_nogross=254; below_min:0
price-derive: BOND_AGGREGATE_CREDIT_MOMENTUM unpriced=125 reason=skipped:legs=125; below_min:0
price-derive: BOND_TIPS_BREAKEVEN_MOMENTUM unpriced=195 reason=skipped:legs=195; below_min:0
price-derive: COMMODITY_USO_RSI2_MR unpriced=254 reason=skipped:nopanel:USO=254; below_min:0
price-derive: HERMES-CRYPTO-ALT-CROSS-MOM unpriced=361 reason=skipped:legs=361; below_min:0
price-derive: FOREX_ZSCORE_REVERSION unpriced=244 reason=skipped:nobars_or_nogross=244; below_min:0
price-derive: OPTIONS_VXX_CONTANGO_TREND unpriced=136 reason=skipped:nobars_or_nogross=136; below_min:0
price-derive: FX_CARRY_LONG_HIGH_YIELD unpriced=414 reason=skipped:nobars_or_nogross=207,nopanel:USDCHF=X=207; below_min:0
price-derive: CR_BTC_DOMINANCE_ROTATION unpriced=335 reason=skipped:nopanel:ETH=335; below_min:0
price-derive: CH-A2 unpriced=1602 reason=ambiguous_tie:open_to_close~adj_open
oos credit_appetite_hyg_vs_ief         is  +0.599% (n=138) -> oos  -0.108% (n= 93, cluster t=-0.46) OOS_FAILS
oos flight_to_quality_tlt_5d           is  -0.282% (n=142) -> oos  -0.220% (n= 95, cluster t=-0.74) OOS_FAILS
oos duration_momentum_tlt_vs_shy       is  +0.268% (n=170) -> oos  +0.175% (n=114, cluster t=0.75) OOS_WEAK
oos carry_roll_lqd_vs_ief              is  +0.383% (n=167) -> oos  -0.043% (n=112, cluster t=-0.21) OOS_FAILS
out-of-sample split: 182 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 116 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 226 row(s) compared, 23 pair(s) disclosed (5 identical, 1 near-identical, 6 containment, 11 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 61
  ...of which backtest-only:             57
  falsifier TRIGGERED (board ELIMINATED): 85
  ...of which still pass all four gates:  7
published population (invariant 4)
  payload closed trades:                 106791
  trade_log.csv rows:                    106791
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106791 vs 106791
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99327/99327  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check + manifest refresh (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check --refresh-manifest

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | t 3.0!=None
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.56     2.88  t 2.56!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 4689b88a6bc6ae7c, trade_log b4675d57312936e6

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-09T18:31:19.915618+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 5 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 5 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 5 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 5 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 5 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 5 | ohlc | XRP-USD_1d.csv |
| AAPL | 11591 | 1980-12-12 | 2026-12-09 | 0 | ohlc | AAPL_1d.csv |
| AUDUSD=X | 5350 | 2006-05-16 | 2026-12-09 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4467 | 2014-09-17 | 2026-12-09 | 0 | ohlc | BTC-USD_1d.csv |
| CL_F | 6603 | 2000-08-23 | 2026-12-09 | 0 | ohlc | CL_F_1d.csv |
| DOGE-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | DOGE-USD_1d.csv |
| ES_F | 6622 | 2000-09-18 | 2026-12-09 | 0 | ohlc | ES_F_1d.csv |
| ETH-USD | 3318 | 2017-11-09 | 2026-12-09 | 0 | ohlc | ETH-USD_1d.csv |
| EURUSD=X | 5974 | 2003-12-01 | 2026-12-09 | 0 | ohlc | EURUSD=X_1d.csv |
| GBPUSD=X | 5986 | 2003-12-01 | 2026-12-09 | 0 | ohlc | GBPUSD=X_1d.csv |
| GC_F | 6595 | 2000-08-30 | 2026-12-09 | 0 | ohlc | GC_F_1d.csv |
| GLD | 5549 | 2004-11-18 | 2026-12-09 | 0 | ohlc | GLD_1d.csv |
| HG_F | 6599 | 2000-08-30 | 2026-12-09 | 0 | ohlc | HG_F_1d.csv |
| HYG | 4949 | 2007-04-11 | 2026-12-09 | 0 | ohlc | HYG_1d.csv |
| IEF | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | IEF_1d.csv |
| IWC | 5363 | 2005-08-16 | 2026-12-09 | 0 | ohlc | IWC_1d.csv |
| IWM | 6674 | 2000-05-26 | 2026-12-09 | 0 | ohlc | IWM_1d.csv |
| LQD | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | LQD_1d.csv |
| MSFT | 10265 | 1986-03-13 | 2026-12-09 | 0 | ohlc | MSFT_1d.csv |
| NG_F | 6600 | 2000-08-30 | 2026-12-09 | 0 | ohlc | NG_F_1d.csv |
| NVDA | 7014 | 1999-01-22 | 2026-12-09 | 0 | ohlc | NVDA_1d.csv |
| QQQ | 6982 | 1999-03-10 | 2026-12-09 | 0 | ohlc | QQQ_1d.csv |
| SHY | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | SHY_1d.csv |
| SI_F | 6596 | 2000-08-30 | 2026-12-09 | 0 | ohlc | SI_F_1d.csv |
| SOL-USD | 2435 | 2020-04-10 | 2026-12-09 | 0 | ohlc | SOL-USD_1d.csv |
| SPX | 24852 | 1928-01-03 | 2026-12-09 | 0 | ohlc | SPX_1d.csv |
| SPY | 8524 | 1993-01-29 | 2026-12-09 | 0 | ohlc | SPY_1d.csv |
| TLT | 6131 | 2002-07-30 | 2026-12-09 | 0 | ohlc | TLT_1d.csv |
| USDJPY=X | 7808 | 1996-10-30 | 2026-12-09 | 0 | ohlc | USDJPY=X_1d.csv |
| VIX | 9306 | 1990-01-02 | 2026-12-09 | 0 | ohlc | VIX_1d.csv |
| VIX3M | 5133 | 2006-07-17 | 2026-12-09 | 0 | ohlc | VIX3M_1d.csv |
| VXX | 2231 | 2018-01-25 | 2026-12-09 | 0 | ohlc | VXX_1d.csv |

panel newest bar: 2026-12-09
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7782 t=  4.99
  EQUITY     n=13179 mean=  1.2795 t= 10.73
  ETF        n=16035 mean=  0.6594 t=  9.16
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5917 t=  2.12
  BOND       n= 5975 mean=  0.0536 t=   1.5
  FUTURES    n=24215 mean=  0.0863 t=  2.53
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1234 mean=  0.2189 t=  0.84

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-09T18:31:19.915618+00:00)  |  current: 2026-12-09T19:08:31.670357+00:00
0 closed trade(s) lost, 0 re-dated backwards, 0 re-dated forwards (panel advanced)

--- Run complete at 2026-12-09T19:09:32.809126+00:00 ---
