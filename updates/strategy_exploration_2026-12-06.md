# Strategy Exploration Run — 2026-12-06T00:56:16.218554+00:00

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
  EURUSD=X: 5971 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7805 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4463 rows
  ETH-USD: 3314 rows
  SOL-USD: 2431 rows
  DOGE-USD: 3314 rows
  CL_F: 6600 rows
  GC_F: 6592 rows
  HG_F: 6596 rows
  NG_F: 6597 rows
  SI_F: 6593 rows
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
  FX-10  FOREX     n=1644 mean=  -0.0357 t= -1.71 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3188 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8754 t=  3.39 pf= 1.94 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 166 mean=   1.2191 t=  0.75 pf= 1.37 wr= 50.0
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15166 mean=  -0.0673 t= -3.87 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6487 mean=   0.0834 t=  1.47 pf= 1.11 wr= 47.1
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
  BOND       BD-04      tips_breakeven           gates=3
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    FU-06      trend_vol_filter         gates=5
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HERMES-N06 vxx_short_contango_h10   gates=5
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
Loaded symbols: []
  [0/144] {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0} -> n=0 mean=None t=None pf=None
  [20/144] {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 20, 'stop_mult': 2.0, 'target_mult': 4.0} -> n=0 mean=None t=None pf=None
  [40/144] {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.5, 'hold': 20, 'stop_mult': 1.5, 'target_mult': 3.0} -> n=0 mean=None t=None pf=None
  [60/144] {'sma_window': 20, 'atr_pct_window': 60, 'atr_pct_quantile': 0.7, 'hold': 10, 'stop_mult': 2.0, 'target_mult': 4.0} -> n=0 mean=None t=None pf=None
  [80/144] {'sma_window': 50, 'atr_pct_window': 60, 'atr_pct_quantile': 0.3, 'hold': 10, 'stop_mult': 1.5, 'target_mult': 3.0} -> n=0 mean=None t=None pf=None
  [100/144] {'sma_window': 50, 'atr_pct_window': 60, 'atr_pct_quantile': 0.5, 'hold': 5, 'stop_mult': 2.0, 'target_mult': 4.0} -> n=0 mean=None t=None pf=None
  [120/144] {'sma_window': 50, 'atr_pct_window': 60, 'atr_pct_quantile': 0.7, 'hold': 5, 'stop_mult': 1.5, 'target_mult': 3.0} -> n=0 mean=None t=None pf=None
  [140/144] {'sma_window': 50, 'atr_pct_window': 60, 'atr_pct_quantile': 0.7, 'hold': 20, 'stop_mult': 2.0, 'target_mult': 4.0} -> n=0 mean=None t=None pf=None

=== TOP 10 VARIANTS ===
STDERR: Traceback (most recent call last):
STDERR:   File "/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/futures_param_sweep.py", line 162, in <module>
STDERR:     print(f"#{i+1}: n={r['n']:4d} mean={r['mean_net_pct']:+.4f}% t={r['t'] if r['t'] else '---':>6} "
STDERR:           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
STDERR: TypeError: unsupported format string passed to NoneType.__format__
FAILED (exit 1)

## 5. Validation gauntlet
--- etf_momentum_validate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/etf_momentum_validate.py
STDERR: /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3: can't open file '/home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/tools/etf_momentum_validate.py': [Errno 2] No such file or directory
FAILED (exit 2)

## 6. Regenerate strategy hub
--- strategy_hub.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/strategy_hub.py
flagged 1 ledger(s) over a year old: gold_real_yield
code links: 74 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
WARN: 15 of 288 code_path(s) are not files in this repo (226 resolve). The page shows those as absent, never as a link.
  by agent: hermes=6, hermes-new-batch4=2, hermes-ooshunt=3, options_data=2, penny_measure=2
  - hermes/HERMES-ETF-MOM63-T3: tools/hermes_new_batch2_backtest.py
  - hermes/HERMES-FX-RSI2: tools/hermes_new_batch2_backtest.py
  - hermes/COMMODITY-GOLD-SILVER-Z60-MR: docs/strategy_hub/trade_ledgers/hermes-new-batch3-gold-silver.json
  - hermes/BOND-YC-STEEPENER-DGS2-10-TLT: docs/strategy_hub/trade_ledgers/hermes-new-batch3-yieldcurve.json
  - hermes-new-batch4/HNB4-FUT-GAP-REV: tools/hermes_new_batch4_backtest.py
  - hermes-new-batch4/HNB4-PENNY-DIPBUY: tools/hermes_new_batch4_backtest.py
  - hermes-ooshunt/R2_best_six_months: research/hermes_edge_lab/ooshunt_verification_2026-12-04.md
  - hermes-ooshunt/R18_crypto_monthly_rp_mom: research/hermes_edge_lab/ooshunt_verification_2026-12-04.md
  - hermes-ooshunt/R13_meme_rev: research/hermes_edge_lab/ooshunt_verification_2026-12-04.md
  - hermes/HERMES-N09: research/hermes_edge_lab/gates_audit3/vol_engine.py
  - hermes/HERMES-N10: research/hermes_edge_lab/gates_audit3/macro_policy_engine.py
  - options_data/OP-01-PROXY: scripts/op01_iv_rank_proxy_measure.py
  +3 more
286 strategies from 50 agent(s)
status: {'ELIMINATED': 81, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 73, 'OBSERVE': 21, 'GATE': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 7. Summary
Total strategies: 286
Status breakdown: {'ELIMINATED': 81, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 73, 'OBSERVE': 21, 'GATE': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=15959 mean=  3.6538 t= 20.85
  EQUITY     n= 7830 mean=  1.2892 t= 12.82
  ETF        n= 7800 mean=  0.7612 t=  9.34
  FOREX      n=11901 mean= -0.0059 t= -0.22
  COMMODITY  n= 3934 mean=  0.5005 t=  2.83
  BOND       n= 3603 mean=  0.0249 t=  0.49
  FUTURES    n=26021 mean=  0.0674 t=  2.62
  PENNY      n=  693 mean=  2.5595 t=  2.09
  MEMECOIN   n=  454 mean=  2.8946 t=  2.57
  OPTIONS    n= 1098 mean=  0.1402 t=  0.48

--- Run complete at 2026-12-06T01:10:45.837243+00:00 ---
# Strategy Exploration Run — 2026-12-06T06:43:11.686673+00:00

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
  EURUSD=X: 5971 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7805 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4463 rows
  ETH-USD: 3314 rows
  SOL-USD: 2431 rows
  DOGE-USD: 3314 rows
  CL_F: 6600 rows
  GC_F: 6592 rows
  HG_F: 6596 rows
  NG_F: 6597 rows
  SI_F: 6593 rows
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
  FX-10  FOREX     n=1644 mean=  -0.0357 t= -1.71 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3188 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8808 t=   3.4 pf= 1.95 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 166 mean=   1.2191 t=  0.75 pf= 1.37 wr= 50.0
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15166 mean=  -0.0675 t= -3.89 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6487 mean=   0.0834 t=  1.47 pf= 1.11 wr= 47.1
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
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.287   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-04      tips_breakeven           gates=3
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    FU-06      trend_vol_filter         gates=5
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HERMES-N06 vxx_short_contango_h10   gates=5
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
flagged 1 ledger(s) over a year old: gold_real_yield
code links: 74 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
WARN: 13 of 288 code_path(s) are not files in this repo (228 resolve). The page shows those as absent, never as a link.
  by agent: hermes=6, hermes-new-batch4=2, hermes-ooshunt=3, options_data=2
  - hermes/HERMES-ETF-MOM63-T3: tools/hermes_new_batch2_backtest.py
  - hermes/HERMES-FX-RSI2: tools/hermes_new_batch2_backtest.py
  - hermes/COMMODITY-GOLD-SILVER-Z60-MR: docs/strategy_hub/trade_ledgers/hermes-new-batch3-gold-silver.json
  - hermes/BOND-YC-STEEPENER-DGS2-10-TLT: docs/strategy_hub/trade_ledgers/hermes-new-batch3-yieldcurve.json
  - hermes-new-batch4/HNB4-FUT-GAP-REV: tools/hermes_new_batch4_backtest.py
  - hermes-new-batch4/HNB4-PENNY-DIPBUY: tools/hermes_new_batch4_backtest.py
  - hermes-ooshunt/R2_best_six_months: research/hermes_edge_lab/ooshunt_verification_2026-12-04.md
  - hermes-ooshunt/R18_crypto_monthly_rp_mom: research/hermes_edge_lab/ooshunt_verification_2026-12-04.md
  - hermes-ooshunt/R13_meme_rev: research/hermes_edge_lab/ooshunt_verification_2026-12-04.md
  - hermes/HERMES-N09: research/hermes_edge_lab/gates_audit3/vol_engine.py
  - hermes/HERMES-N10: research/hermes_edge_lab/gates_audit3/macro_policy_engine.py
  - options_data/OP-01-PROXY: scripts/op01_iv_rank_proxy_measure.py
  +1 more
286 strategies from 50 agent(s)
status: {'ELIMINATED': 81, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 73, 'OBSERVE': 21, 'GATE': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only
flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 53
  ...of which backtest-only:             49
  falsifier TRIGGERED (board ELIMINATED): 62
  ...of which still pass all four gates:  0
published population (invariant 4)
  payload closed trades:                 79365
  trade_log.csv rows:                    79365
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      79365 vs 79365
  stamp kinds json/csv:                  intraday 2567/2567  date_only 71901/71901  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  WARN  1 ledger-presence: 34 row(s) claim n>0 with no ledger trades (HEN-ETF_MOM_126_21_42, HEN-TAC-CRY-KELTNER, HEN-TAC-CRY-DONCH20, HEN-TAC-CRY-BBBREAK...)
  WARN  3 clustered-t-without-clock: 27 row(s) publish a t from one cluster (PC-01, T-EQUITY-01, T-ETF-01, T-FOREX-04)
OK (exit 0)
--- hub_ledger_export.py --check (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check
  stamp_unknown            30   10.5%

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | win_rate 55.42!=53.176
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     5.94     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 5.94!=None
  E1-MIMO                    DRIFT          169      169    1.0078    1.0078      3.8     2.17  win_rate 64.5!=71.598
  R3-MIMO                    DRIFT          329      329   11.2302   11.2302     4.15     3.35  win_rate 59.3!=58.359
  HERMES-ETF-MOM126-T3       DRIFT          294      294    1.5369    1.5369      2.9     1.85  win_rate 67.3!=66.667
  S1-MIMO                    DRIFT          246      246    2.5674    2.5674     3.82     2.15  win_rate 63.01!=63.415

t basis of the published t: {"clustered": 69, "None": 102, "both": 87, "iid": 28}
rows whose t_source label disagrees with the basis that reproduced it: 1
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 16 DRIFT + 34 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 286
Status breakdown: {'ELIMINATED': 81, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 73, 'OBSERVE': 21, 'GATE': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=15959 mean=  3.6539 t= 20.85
  EQUITY     n= 7830 mean=  1.2892 t= 12.82
  ETF        n= 7800 mean=  0.7613 t=  9.35
  FOREX      n=11901 mean= -0.0059 t= -0.22
  COMMODITY  n= 3934 mean=  0.5008 t=  2.84
  BOND       n= 3603 mean=  0.0249 t=  0.49
  FUTURES    n=26021 mean=  0.0673 t=  2.62
  PENNY      n=  693 mean=  2.5595 t=  2.09
  MEMECOIN   n=  454 mean=  2.8946 t=  2.57
  OPTIONS    n= 1098 mean=  0.1402 t=  0.48

--- Run complete at 2026-12-06T06:59:47.894704+00:00 ---
# Strategy Exploration Run — 2026-12-06T12:45:42.666807+00:00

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
  EURUSD=X: 5971 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7805 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4464 rows
  ETH-USD: 3315 rows
  SOL-USD: 2432 rows
  DOGE-USD: 3315 rows
  CL_F: 6600 rows
  GC_F: 6592 rows
  HG_F: 6596 rows
  NG_F: 6597 rows
  SI_F: 6593 rows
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
  FX-10  FOREX     n=1644 mean=  -0.0357 t= -1.71 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3188 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8808 t=   3.4 pf= 1.95 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 166 mean=   1.2191 t=  0.75 pf= 1.37 wr= 50.0
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15166 mean=  -0.0675 t= -3.89 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6487 mean=   0.0834 t=  1.47 pf= 1.11 wr= 47.1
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
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.287   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-04      tips_breakeven           gates=3
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    FU-06      trend_vol_filter         gates=5
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HERMES-N06 vxx_short_contango_h10   gates=5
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
oos luxalgo_confluence                 is  -0.004% (n=259) -> oos  -0.045% (n=176, cluster t=0.16) OOS_FAILS
oos claude_ml_moderate_mut             is  +0.386% (n= 90) -> oos  +0.792% (n= 64, cluster t=-0.22) OOS_WEAK
oos vol_squeeze_trend                  is  +1.891% (n=502) -> oos  +1.862% (n=337, cluster t=4.85) OOS_HOLDS
oos sma50_trend_h20_2atr               is  +8.425% (n=230) -> oos  +3.287% (n=155, cluster t=2.64) OOS_HOLDS
oos sma200_trend_h60_3atr              is  +2.200% (n=377) -> oos  +1.389% (n=255, cluster t=1.47) OOS_WEAK
oos donchian20_breakout_h40_2atr       is  +1.674% (n=373) -> oos  +1.289% (n=250, cluster t=1.01) OOS_WEAK
oos doge_btc_ratio_lb10                is +12.940% (n= 75) -> oos  +0.877% (n= 50, cluster t=0.33) OOS_WEAK
oos vxx_short_contango_h10             is  +1.188% (n=116) -> oos  +0.720% (n= 78, cluster t=0.54) OOS_WEAK
oos turn_of_month_long_spy             is  +0.375% (n=244) -> oos  +0.223% (n=163, cluster t=1.67) OOS_WEAK
oos vix_collapse_long_spy_h10          is  +0.321% (n= 84) -> oos  +0.832% (n= 57, cluster t=2.15) OOS_WEAK
oos dff_low_regime_long_spy_h21        is  +1.205% (n= 74) -> oos  +1.111% (n= 50, cluster t=1.99) OOS_WEAK
oos iv_rank_low_long_vol_vxx_proxy     is  -1.016% (n= 81) -> oos  +0.747% (n= 56, cluster t=0.53) OOS_WEAK
out-of-sample split: 119 rules checked
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 1 ledger(s) over a year old: gold_real_yield
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
code links: every code_path resolves to a file in this repo
292 strategies from 51 agent(s)
status: {'ELIMINATED': 81, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 79, 'OBSERVE': 21, 'GATE': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only
flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 59
  ...of which backtest-only:             55
  falsifier TRIGGERED (board ELIMINATED): 62
  ...of which still pass all four gates:  0
published population (invariant 4)
  payload closed trades:                 79365
  trade_log.csv rows:                    79365
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      79365 vs 79365
  stamp kinds json/csv:                  intraday 2567/2567  date_only 71901/71901  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  WARN  1 ledger-presence: 40 row(s) claim n>0 with no ledger trades (HEN-ETF_MOM_126_21_42, HEN-TAC-CRY-KELTNER, HEN-TAC-CRY-DONCH20, HEN-TAC-CRY-BBBREAK...)
  WARN  3 clustered-t-without-clock: 27 row(s) publish a t from one cluster (PC-01, T-EQUITY-01, T-ETF-01, T-FOREX-04)
OK (exit 0)
--- hub_ledger_export.py --check (invariant 2, warn-only) ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_ledger_export.py --no-sidecars --check
  stamp_unknown            30   10.3%

WORST OFFENDERS (top 10: DRIFT by gap, then NO_LEDGER by claim size, then SUBSET by n gap)
  row_id                     verdict      n_pub    n_der  mean_pub  mean_der    t_pub   pf_pub  gap / kind
  R6_crypto_rp_mom_top3      DRIFT          803      803    1.5705    1.5705      3.0     1.57  n_clusters 319!=1 | design_effect 2.52!=803.0 | win_rate 55.42!=53.176
  HNB4-PENNY-DIPBUY          DRIFT          347      347   -0.4962   -0.4962    -1.08     0.87  n_clusters 296!=1 | design_effect 1.17!=347.0 | t -1.08!=None
  HNB4-FUT-GAP-REV           DRIFT          234      234   -0.0646   -0.0646    -0.46     0.91  n_clusters 234!=1 | design_effect 1.0!=234.0
  R18_crypto_monthly_rp_mom  DRIFT          213      213    6.6812    6.6812     1.44      2.0  n_clusters 76!=1 | design_effect 2.8!=213.0 | t 1.44!=None
  R2_best_six_months         DRIFT          102      102    5.3674    5.3674      2.2     3.36  n_clusters 17!=1 | design_effect 6.0!=102.0 | t 2.2!=None
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     5.94     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 5.94!=None
  E1-MIMO                    DRIFT          169      169    1.0078    1.0078      3.8     2.17  win_rate 64.5!=71.598
  R3-MIMO                    DRIFT          329      329   11.2302   11.2302     4.15     3.35  win_rate 59.3!=58.359
  HERMES-ETF-MOM126-T3       DRIFT          294      294    1.5369    1.5369      2.9     1.85  win_rate 67.3!=66.667
  S1-MIMO                    DRIFT          246      246    2.5674    2.5674     3.82     2.15  win_rate 63.01!=63.415

t basis of the published t: {"clustered": 69, "None": 108, "both": 87, "iid": 28}
rows whose t_source label disagrees with the basis that reproduced it: 1
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 16 DRIFT + 40 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 292
Status breakdown: {'ELIMINATED': 81, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 79, 'OBSERVE': 21, 'GATE': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=15959 mean=  3.6537 t= 20.85
  EQUITY     n= 7830 mean=  1.2892 t= 12.82
  ETF        n= 7800 mean=  0.7613 t=  9.35
  FOREX      n=11901 mean= -0.0059 t= -0.22
  COMMODITY  n= 3934 mean=  0.5008 t=  2.84
  BOND       n= 3603 mean=  0.0249 t=  0.49
  FUTURES    n=26021 mean=  0.0673 t=  2.62
  PENNY      n=  693 mean=  2.5595 t=  2.09
  MEMECOIN   n=  454 mean=  2.8946 t=  2.57
  OPTIONS    n= 1098 mean=  0.1402 t=  0.48

--- Run complete at 2026-12-06T13:04:59.250731+00:00 ---
# Strategy Exploration Run — 2026-12-06T17:57:09.644479+00:00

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
  EURUSD=X: 5971 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7805 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4464 rows
  ETH-USD: 3315 rows
  SOL-USD: 2432 rows
  DOGE-USD: 3315 rows
  CL_F: 6600 rows
  GC_F: 6592 rows
  HG_F: 6596 rows
  NG_F: 6597 rows
  SI_F: 6593 rows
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
  FX-10  FOREX     n=1644 mean=  -0.0357 t= -1.71 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3188 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8808 t=   3.4 pf= 1.95 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 166 mean=   1.2191 t=  0.75 pf= 1.37 wr= 50.0
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15166 mean=  -0.0675 t= -3.89 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6487 mean=   0.0834 t=  1.47 pf= 1.11 wr= 47.1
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
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.287   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-04      tips_breakeven           gates=3
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HERMES-N06 vxx_short_contango_h10   gates=5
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
oos luxalgo_confluence                 is  -0.004% (n=259) -> oos  -0.045% (n=176, cluster t=0.16) OOS_FAILS
oos claude_ml_moderate_mut             is  +0.386% (n= 90) -> oos  +0.792% (n= 64, cluster t=-0.22) OOS_WEAK
oos vol_squeeze_trend                  is  +1.891% (n=502) -> oos  +1.862% (n=337, cluster t=4.85) OOS_HOLDS
oos sma50_trend_h20_2atr               is  +8.425% (n=230) -> oos  +3.287% (n=155, cluster t=2.64) OOS_HOLDS
oos sma200_trend_h60_3atr              is  +2.200% (n=377) -> oos  +1.389% (n=255, cluster t=1.47) OOS_WEAK
oos donchian20_breakout_h40_2atr       is  +1.674% (n=373) -> oos  +1.289% (n=250, cluster t=1.01) OOS_WEAK
oos doge_btc_ratio_lb10                is +12.940% (n= 75) -> oos  +0.877% (n= 50, cluster t=0.33) OOS_WEAK
oos vxx_short_contango_h10             is  +1.188% (n=116) -> oos  +0.720% (n= 78, cluster t=0.54) OOS_WEAK
oos turn_of_month_long_spy             is  +0.375% (n=244) -> oos  +0.223% (n=163, cluster t=1.67) OOS_WEAK
oos vix_collapse_long_spy_h10          is  +0.321% (n= 84) -> oos  +0.832% (n= 57, cluster t=2.15) OOS_WEAK
oos dff_low_regime_long_spy_h21        is  +1.205% (n= 74) -> oos  +1.111% (n= 50, cluster t=1.99) OOS_WEAK
oos iv_rank_low_long_vol_vxx_proxy     is  -1.016% (n= 81) -> oos  +0.747% (n= 56, cluster t=0.53) OOS_WEAK
out-of-sample split: 138 rules checked
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 1 ledger(s) over a year old: gold_real_yield
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
code links: every code_path resolves to a file in this repo
296 strategies from 52 agent(s)
status: {'ELIMINATED': 84, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 79, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only
flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 59
  ...of which backtest-only:             55
  falsifier TRIGGERED (board ELIMINATED): 62
  ...of which still pass all four gates:  0
published population (invariant 4)
  payload closed trades:                 79440
  trade_log.csv rows:                    79440
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      79440 vs 79440
  stamp kinds json/csv:                  intraday 2567/2567  date_only 71976/71976  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  WARN  1 ledger-presence: 40 row(s) claim n>0 with no ledger trades (HEN-ETF_MOM_126_21_42, HEN-TAC-CRY-KELTNER, HEN-TAC-CRY-DONCH20, HEN-TAC-CRY-BBBREAK...)
  WARN  3 clustered-t-without-clock: 27 row(s) publish a t from one cluster (PC-01, T-EQUITY-01, T-ETF-01, T-FOREX-04)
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
  R13_meme_rev               DRIFT           53       53    5.9558    5.9558     5.94     9.72  n_clusters 34!=1 | design_effect 1.56!=53.0 | t 5.94!=None
  E1-MIMO                    DRIFT          169      169    1.0078    1.0078      3.8     2.17  win_rate 64.5!=71.598
  R3-MIMO                    DRIFT          329      329   11.2302   11.2302     4.15     3.35  win_rate 59.3!=58.359
  HERMES-ETF-MOM126-T3       DRIFT          294      294    1.5369    1.5369      2.9     1.85  win_rate 67.3!=66.667
  S1-MIMO                    DRIFT          246      246    2.5674    2.5674     3.82     2.15  win_rate 63.01!=63.415

t basis of the published t: {"clustered": 69, "None": 109, "both": 90, "iid": 28}
rows whose t_source label disagrees with the basis that reproduced it: 1
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 16 DRIFT + 40 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 84, 'ACCUMULATING': 65, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 79, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=15959 mean=  3.6537 t= 20.85
  EQUITY     n= 7830 mean=  1.2892 t= 12.82
  ETF        n= 7800 mean=  0.7613 t=  9.35
  FOREX      n=11901 mean= -0.0059 t= -0.22
  COMMODITY  n= 3934 mean=  0.5008 t=  2.84
  BOND       n= 3603 mean=  0.0249 t=  0.49
  FUTURES    n=26021 mean=  0.0673 t=  2.62
  PENNY      n=  693 mean=  2.5595 t=  2.09
  MEMECOIN   n=  454 mean=  2.8946 t=  2.57
  OPTIONS    n= 1098 mean=  0.1402 t=  0.48

--- Run complete at 2026-12-06T18:13:35.449308+00:00 ---
# Strategy Exploration Run — 2026-12-06T18:32:53.530268+00:00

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
  EURUSD=X: 5971 rows
  GBPUSD=X: 5984 rows
  USDJPY=X: 7805 rows
  AUDUSD=X: 5348 rows
  BTC-USD: 4464 rows
  ETH-USD: 3315 rows
  SOL-USD: 2432 rows
  DOGE-USD: 3315 rows
  CL_F: 6600 rows
  GC_F: 6592 rows
  HG_F: 6596 rows
  NG_F: 6597 rows
  SI_F: 6593 rows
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
  FX-10  FOREX     n=1644 mean=  -0.0357 t= -1.71 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.3188 t=  2.99 pf= 3.81 wr= 66.7
  CM-05  COMMODITY n= 170 mean=   1.8808 t=   3.4 pf= 1.95 wr= 57.6
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 166 mean=   1.2191 t=  0.75 pf= 1.37 wr= 50.0
  CM-12  COMMODITY n= 600 mean=  -0.5506 t=  -1.1 pf= 0.67 wr= 46.5
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 117 mean=  -0.3449 t= -1.84 pf= 0.62 wr= 45.3
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0829 t= -1.01 pf= 0.85 wr= 45.1
  BD-07  BOND      n= 350 mean=    0.015 t=  0.11 pf= 1.02 wr= 51.7
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15166 mean=  -0.0675 t= -3.89 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6487 mean=   0.0834 t=  1.47 pf= 1.11 wr= 47.1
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
dual_momentum_12_1         COMMODITY    979   +0.831   +0.327   -0.120   0.287   True WEAK        
connors_rsi2_uptrend       ETF         2085   +0.126   +0.031   -0.080   0.273   True WEAK        
atr_compression_breakout   EQUITY       129   +0.947   +0.200   -0.417   0.267   True WEAK        
keltner_breakout           ETF          923   +0.210   +0.040   -0.069   0.261   True WEAK        

Best hub row per class (gates passed):
  BOND       BD-04      tips_breakeven           gates=3
  COMMODITY  CM-05      gold_silver_ratio        gates=7
  CRYPTO     R3-MIMO    R3 BTC-regime-gated brea gates=8
  EQUITY     S1-MIMO    S1_mega_rsi30_20d        gates=8
  ETF        ETF-SWEEP-1 top3_mom126_skip21_hold4 gates=8
  FOREX      HERMES-02  forex_zscore_200d_fade   gates=7
  FUTURES    BH-ES      buyhold_es               gates=7
  MEMECOIN   R13_meme_rev Memecoin RSI(14)<25 belo gates=8
  OPTIONS    HERMES-N06 vxx_short_contango_h10   gates=5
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
oos luxalgo_confluence                 is  -0.004% (n=259) -> oos  -0.045% (n=176, cluster t=0.16) OOS_FAILS
oos claude_ml_moderate_mut             is  +0.386% (n= 90) -> oos  +0.792% (n= 64, cluster t=-0.22) OOS_WEAK
oos vol_squeeze_trend                  is  +1.891% (n=502) -> oos  +1.862% (n=337, cluster t=4.85) OOS_HOLDS
oos sma50_trend_h20_2atr               is  +8.425% (n=230) -> oos  +3.287% (n=155, cluster t=2.64) OOS_HOLDS
oos sma200_trend_h60_3atr              is  +2.200% (n=377) -> oos  +1.389% (n=255, cluster t=1.47) OOS_WEAK
oos donchian20_breakout_h40_2atr       is  +1.674% (n=373) -> oos  +1.289% (n=250, cluster t=1.01) OOS_WEAK
oos doge_btc_ratio_lb10                is +12.940% (n= 75) -> oos  +0.877% (n= 50, cluster t=0.33) OOS_WEAK
oos vxx_short_contango_h10             is  +1.188% (n=116) -> oos  +0.720% (n= 78, cluster t=0.54) OOS_WEAK
oos turn_of_month_long_spy             is  +0.375% (n=244) -> oos  +0.223% (n=163, cluster t=1.67) OOS_WEAK
oos vix_collapse_long_spy_h10          is  +0.321% (n= 84) -> oos  +0.832% (n= 57, cluster t=2.15) OOS_WEAK
oos dff_low_regime_long_spy_h21        is  +1.205% (n= 74) -> oos  +1.111% (n= 50, cluster t=1.99) OOS_WEAK
oos iv_rank_low_long_vol_vxx_proxy     is  -1.016% (n= 81) -> oos  +0.747% (n= 56, cluster t=0.53) OOS_WEAK
out-of-sample split: 138 rules checked
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 1 ledger(s) over a year old: gold_real_yield
code links: 88 row(s) relinked, 38 row(s) retagged from the registry BLOCKED table
code links: every code_path resolves to a file in this repo
296 strategies from 52 agent(s)
status: {'ELIMINATED': 83, 'ACCUMULATING': 71, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 74, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
wrote docs/strategy_hub/strategies.html and strategies_hub.json
OK (exit 0)

## 6b. Hub integrity gate (warn-only)
--- hub_flaw_audit.py --warn-only ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/hub_flaw_audit.py --hub docs/strategy_hub/strategies_hub.json --trades docs/strategy_hub/all_trades.json --trade-log docs/strategy_hub/trade_log.csv --warn-only

flat P/L (|mean| < 0.0005 %/trade):      2
    SPY_GAP_FADE  mean=-0.0003 n=209 t=-0.29
    FOREX_CONNORS_RSI2  mean=0.0004 n=987 t=0.97

gates (n>=100, t>=2, pf>=1.2, mean>0)
  rows passing all four:                 54
  ...of which backtest-only:             50
  falsifier TRIGGERED (board ELIMINATED): 59
  ...of which still pass all four gates:  0
published population (invariant 4)
  payload closed trades:                 79440
  trade_log.csv rows:                    79440
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      79440 vs 79440
  stamp kinds json/csv:                  intraday 2567/2567  date_only 71976/71976  unknown 4897/4897

integrity gate (WARN mode, invariants 1/3/4; 2 is delegated to hub_ledger_export.py --check)
  WARN  1 ledger-presence: 40 row(s) claim n>0 with no ledger trades (HEN-ETF_MOM_126_21_42, HEN-TAC-CRY-KELTNER, HEN-TAC-CRY-DONCH20, HEN-TAC-CRY-BBBREAK...)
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

t basis of the published t: {"clustered": 58, "None": 154, "both": 81, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 3
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6

CANARY FAILED: 34 DRIFT + 40 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 83, 'ACCUMULATING': 71, 'BLOCKED_ON_DATA': 34, 'CANDIDATE': 74, 'OBSERVE': 22, 'GATE': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=15959 mean=  3.6537 t=  4.41
  EQUITY     n= 7830 mean=  1.2892 t=   7.2
  ETF        n= 7800 mean=  0.7613 t=  6.45
  FOREX      n=11901 mean= -0.0059 t= -0.23
  COMMODITY  n= 3934 mean=  0.5008 t=  1.87
  BOND       n= 3603 mean=  0.0249 t=  0.58
  FUTURES    n=26021 mean=  0.0673 t=  2.39
  PENNY      n=  693 mean=  2.5595 t=   2.1
  MEMECOIN   n=  454 mean=  2.8946 t=  2.55
  OPTIONS    n= 1098 mean=  0.1402 t=  0.52

--- Run complete at 2026-12-06T18:45:16.297288+00:00 ---
