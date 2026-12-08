# Strategy Exploration Run — 2026-12-07T00:58:15.581286+00:00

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

  AAPL: 11588 rows
  MSFT: 10262 rows
  NVDA: 7011 rows
  EURUSD=X: 5972 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7806 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4464 rows
  ETH-USD: 3315 rows
  SOL-USD: 2432 rows
  DOGE-USD: 3315 rows
  CL_F: 6601 rows
  GC_F: 6593 rows
  HG_F: 6597 rows
  NG_F: 6598 rows
  SI_F: 6594 rows
  VIX: 9303 rows
  VIX3M: 5130 rows
  VXX: 2228 rows
  SPX: 24849 rows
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
  FX-10  FOREX     n=1645 mean=  -0.0357 t= -1.71 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.2142 t=  2.97 pf= 3.79 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8929 t=  3.43 pf= 1.96 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2128 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15169 mean=  -0.0672 t= -3.87 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6488 mean=   0.0835 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.833   +0.328   -0.120   0.289   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       CH-C6      carry_roll_lqd_vs_ief    gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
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
STDERR: /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3: can't open file '/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/etf_momentum_validate.py': [Errno 2] No such file or directory
FAILED (exit 2)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
oos turn_of_month_long_spy_k3          is  +0.235% (n=244) -> oos  +0.103% (n=164, cluster t=0.78) OOS_WEAK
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
out-of-sample split: 174 rules checked
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 2 ledger(s) over a year old: gold_real_yield, ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
code links: every code_path resolves to a file in this repo
296 strategies from 52 agent(s)
status: {'ELIMINATED': 91, 'ACCUMULATING': 74, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 63, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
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
  falsifier TRIGGERED (board ELIMINATED): 66
  ...of which still pass all four gates:  3
published population (invariant 4)
  payload closed trades:                 109084
  trade_log.csv rows:                    109084
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      109084 vs 109084
  stamp kinds json/csv:                  intraday 2567/2567  date_only 101620/101620  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  PASS  no violation in the invariants this tool owns
OK (exit 0)
--- hub_ledger_export.py --check (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check
  stamp_unknown            30   10.1%

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | win_rate 55.42!=53.176
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     3.53     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 3.53!=None
  HERMES-CRYPTO-MTF20-50     DRIFT         1859     1859    6.7044    6.7044     2.71     2.73  t 2.71!=14.487
  HERMES-CRYPTO-MTF20-100    DRIFT         1697     1697    6.9672    6.9672     3.28     2.87  t 3.28!=14.137
  HERMES-CRYPTO-VOLTREND20   DRIFT         4412     4412    3.3024    3.3024     1.36     1.59  t 1.36!=10.346
  E1-MIMO                    DRIFT          169      169    1.0078    1.0078      3.8     2.17  win_rate 64.5!=71.598

t basis of the published t: {"clustered": 76, "None": 124, "both": 93, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 3
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 44 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 91, 'ACCUMULATING': 74, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 63, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7829 t=  4.99
  EQUITY     n=13178 mean=   1.289 t= 10.81
  ETF        n=16275 mean=  0.6832 t=  9.12
  FOREX      n=19483 mean= -0.0158 t= -0.56
  COMMODITY  n= 4241 mean=  0.6098 t=  2.19
  BOND       n= 5975 mean=  0.0538 t=   1.5
  FUTURES    n=26243 mean=   0.081 t=  2.54
  PENNY      n= 4191 mean=  0.4822 t=  2.24
  MEMECOIN   n=  618 mean=  4.0908 t=   3.5
  OPTIONS    n= 1234 mean=  0.2981 t=  1.15

--- Run complete at 2026-12-07T01:15:08.676221+00:00 ---
# Strategy Exploration Run — 2026-12-07T06:58:17.543780+00:00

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

  AAPL: 11588 rows
  MSFT: 10262 rows
  NVDA: 7011 rows
  EURUSD=X: 5972 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7806 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4464 rows
  ETH-USD: 3315 rows
  SOL-USD: 2432 rows
  DOGE-USD: 3315 rows
  CL_F: 6601 rows
  GC_F: 6593 rows
  HG_F: 6597 rows
  NG_F: 6598 rows
  SI_F: 6594 rows
  VIX: 9303 rows
  VIX3M: 5130 rows
  VXX: 2228 rows
  SPX: 24849 rows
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
  FX-10  FOREX     n=1645 mean=  -0.0356 t=  -1.7 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.2482 t=  2.98 pf= 3.79 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8794 t=   3.4 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2056 t=  0.74 pf= 1.37 wr= 49.7
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15169 mean=  -0.0672 t= -3.87 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6488 mean=   0.0832 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.832   +0.327   -0.120   0.287   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       CH-C6      carry_roll_lqd_vs_ief    gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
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
STDERR: /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3: can't open file '/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/etf_momentum_validate.py': [Errno 2] No such file or directory
FAILED (exit 2)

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
code links: every code_path resolves to a file in this repo
296 strategies from 52 agent(s)
status: {'ELIMINATED': 100, 'ACCUMULATING': 70, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 58, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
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
  payload closed trades:                 106779
  trade_log.csv rows:                    106779
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106779 vs 106779
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99315/99315  unknown 4897/4897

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
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.57     2.88  t 2.57!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 3
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 37 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 100, 'ACCUMULATING': 70, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 58, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7829 t=  4.99
  EQUITY     n=13178 mean=   1.289 t= 10.81
  ETF        n=16032 mean=   0.663 t=  9.21
  FOREX      n=19483 mean= -0.0158 t= -0.56
  COMMODITY  n= 4241 mean=  0.6092 t=  2.19
  BOND       n= 5975 mean=  0.0538 t=   1.5
  FUTURES    n=24207 mean=    0.09 t=  2.64
  PENNY      n= 4165 mean=  0.5632 t=  2.78
  MEMECOIN   n=  618 mean=  4.0908 t=   3.5
  OPTIONS    n= 1234 mean=  0.2981 t=  1.15

--- Run complete at 2026-12-07T07:20:51.940057+00:00 ---
# Strategy Exploration Run — 2026-12-07T12:42:28.428059+00:00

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

  AAPL: 11588 rows
  MSFT: 10262 rows
  NVDA: 7011 rows
  EURUSD=X: 5972 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7806 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4465 rows
  ETH-USD: 3316 rows
  SOL-USD: 2433 rows
  DOGE-USD: 3316 rows
  CL_F: 6601 rows
  GC_F: 6593 rows
  HG_F: 6597 rows
  NG_F: 6598 rows
  SI_F: 6594 rows
  VIX: 9304 rows
  VIX3M: 5130 rows
  VXX: 2228 rows
  SPX: 24849 rows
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
  FX-10  FOREX     n=1645 mean=  -0.0352 t= -1.69 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.1927 t=  2.97 pf= 3.78 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8705 t=  3.38 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2107 t=  0.75 pf= 1.37 wr= 49.7
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15169 mean=  -0.0673 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6488 mean=   0.0832 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.830   +0.326   -0.120   0.285   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       CH-C6      carry_roll_lqd_vs_ief    gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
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
STDERR: /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3: can't open file '/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/etf_momentum_validate.py': [Errno 2] No such file or directory
FAILED (exit 2)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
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
code links: every code_path resolves to a file in this repo
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
296 strategies from 52 agent(s)
status: {'ELIMINATED': 100, 'ACCUMULATING': 57, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 65, 'GATE': 4, 'CANDIDATE': 27, 'RETIRED': 8}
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
  payload closed trades:                 106779
  trade_log.csv rows:                    106779
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106779 vs 106779
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99315/99315  unknown 4897/4897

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
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.57     2.88  t 2.57!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 3
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 37 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 100, 'ACCUMULATING': 57, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 65, 'GATE': 4, 'CANDIDATE': 27, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7829 t=  4.99
  EQUITY     n=13178 mean=   1.289 t= 10.81
  ETF        n=16032 mean=  0.6629 t=  9.21
  FOREX      n=19483 mean= -0.0157 t= -0.56
  COMMODITY  n= 4241 mean=  0.6087 t=  2.19
  BOND       n= 5975 mean=  0.0538 t=   1.5
  FUTURES    n=24207 mean=  0.0899 t=  2.64
  PENNY      n= 4165 mean=  0.5632 t=  2.78
  MEMECOIN   n=  618 mean=  4.0908 t=   3.5
  OPTIONS    n= 1234 mean=  0.2981 t=  1.15

--- Run complete at 2026-12-07T12:54:32.789619+00:00 ---
# Strategy Exploration Run — 2026-12-07T18:44:33.115869+00:00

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

  AAPL: 11589 rows
  MSFT: 10263 rows
  NVDA: 7012 rows
  EURUSD=X: 5972 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7806 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4465 rows
  ETH-USD: 3316 rows
  SOL-USD: 2433 rows
  DOGE-USD: 3316 rows
  CL_F: 6601 rows
  GC_F: 6593 rows
  HG_F: 6597 rows
  NG_F: 6598 rows
  SI_F: 6594 rows
  VIX: 9304 rows
  VIX3M: 5131 rows
  VXX: 2229 rows
  SPX: 24850 rows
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
  FX-10  FOREX     n=1645 mean=  -0.0353 t= -1.69 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.1902 t=  2.97 pf= 3.78 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8683 t=  3.38 pf= 1.93 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2193 t=  0.75 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0842 t= -1.03 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=   0.0151 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15169 mean=  -0.0674 t= -3.88 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6488 mean=   0.0831 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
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
  BOND       CH-C6      carry_roll_lqd_vs_ief    gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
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
STDERR: /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3: can't open file '/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/etf_momentum_validate.py': [Errno 2] No such file or directory
FAILED (exit 2)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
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
code links: every code_path resolves to a file in this repo
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
296 strategies from 52 agent(s)
status: {'ELIMINATED': 100, 'ACCUMULATING': 57, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 65, 'GATE': 4, 'CANDIDATE': 27, 'RETIRED': 8}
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
  payload closed trades:                 106781
  trade_log.csv rows:                    106781
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106781 vs 106781
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99317/99317  unknown 4897/4897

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
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.57     2.88  t 2.57!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 3
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 37 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 100, 'ACCUMULATING': 57, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 65, 'GATE': 4, 'CANDIDATE': 27, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7829 t=  4.99
  EQUITY     n=13178 mean=  1.2889 t= 10.81
  ETF        n=16034 mean=  0.6626 t=   9.2
  FOREX      n=19483 mean= -0.0157 t= -0.56
  COMMODITY  n= 4241 mean=  0.6089 t=  2.19
  BOND       n= 5975 mean=  0.0538 t=   1.5
  FUTURES    n=24207 mean=  0.0898 t=  2.64
  PENNY      n= 4165 mean=  0.5632 t=  2.78
  MEMECOIN   n=  618 mean=  4.0908 t=   3.5
  OPTIONS    n= 1234 mean=  0.2981 t=  1.15

--- Run complete at 2026-12-07T19:06:05.491475+00:00 ---
# Strategy Exploration Run — 2026-12-07T23:44:48.654372+00:00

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

  AAPL: 11589 rows
  MSFT: 10263 rows
  NVDA: 7012 rows
  EURUSD=X: 5972 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7806 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4465 rows
  ETH-USD: 3316 rows
  SOL-USD: 2433 rows
  DOGE-USD: 3316 rows
  CL_F: 6601 rows
  GC_F: 6593 rows
  HG_F: 6597 rows
  NG_F: 6598 rows
  SI_F: 6594 rows
  VIX: 9304 rows
  VIX3M: 5131 rows
  VXX: 2229 rows
  SPX: 24850 rows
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
  FX-10  FOREX     n=1645 mean=   -0.039 t= -1.85 pf= 0.88 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.2142 t=  2.97 pf= 3.79 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8748 t=  3.39 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 167 mean=   1.2266 t=  0.76 pf= 1.37 wr= 50.3
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0835 t= -1.02 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=   0.0146 t=   0.1 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15169 mean=  -0.0674 t= -3.89 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6488 mean=   0.0832 t=  1.47 pf= 1.11 wr= 47.1
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  57 mean=  -1.4561 t= -0.62 pf=  0.8 wr= 40.4
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  BD-02  BOND      n= 105 mean=  -0.2441 t=  -0.7 pf= 0.83 wr= 44.8
  BD-04  BOND      n=  85 mean=   0.4836 t=  0.99 pf= 1.35 wr= 49.4
  BD-08  BOND      n= 143 mean=   0.2718 t=  0.81 pf=  1.2 wr= 51.7
  BD-10  BOND      n= 122 mean=  -0.1853 t= -0.45 pf= 0.89 wr= 54.9
  CM-04  COMMODITY n=  97 mean=   0.9281 t=  1.95 pf= 1.66 wr= 57.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/unblocked_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_unblocked.json
OK (exit 0)

## 3b. Exploration sweep
--- strategy_explorer.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_explorer.py
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    979   +0.828   +0.324   -0.120   0.283   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       CH-C6      carry_roll_lqd_vs_ief    gates=5
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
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
STDERR: /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3: can't open file '/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/etf_momentum_validate.py': [Errno 2] No such file or directory
FAILED (exit 2)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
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
code links: every code_path resolves to a file in this repo
pbo cscv artifact current (pbo=0.0)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 201 row(s) compared, 21 pair(s) disclosed (5 identical, 1 near-identical, 4 containment, 11 overlap; 2 cross-class); 36 row(s) without a symbol excluded from pairing
296 strategies from 52 agent(s)
status: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 70, 'GATE': 4, 'CANDIDATE': 21, 'QUARANTINED': 4, 'RETIRED': 8}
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
  payload closed trades:                 106781
  trade_log.csv rows:                    106781
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      106781 vs 106781
  stamp kinds json/csv:                  intraday 2567/2567  date_only 99317/99317  unknown 4897/4897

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
  HERMES-EQUITY-RSI-LLY14-30 DRIFT          410      410    2.2448    2.2448     2.57     2.88  t 2.57!=7.657

t basis of the published t: {"clustered": 73, "None": 124, "both": 96, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 3
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 37 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 98, 'ACCUMULATING': 56, 'BLOCKED_ON_DATA': 35, 'OBSERVE': 70, 'GATE': 4, 'CANDIDATE': 21, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17499 mean=  3.7827 t=  4.99
  EQUITY     n=13178 mean=  1.2875 t= 10.79
  ETF        n=16034 mean=  0.6622 t=   9.2
  FOREX      n=19483 mean= -0.0161 t= -0.57
  COMMODITY  n= 4241 mean=  0.5935 t=  2.13
  BOND       n= 5975 mean=  0.0538 t=   1.5
  FUTURES    n=24207 mean=  0.0861 t=  2.53
  PENNY      n= 4165 mean=  0.5632 t=  2.78
  MEMECOIN   n=  618 mean=  4.0743 t=  3.48
  OPTIONS    n= 1234 mean=  0.2981 t=  1.15

--- Run complete at 2026-12-08T00:01:45.088678+00:00 ---
