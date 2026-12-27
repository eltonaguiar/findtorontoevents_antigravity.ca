# Strategy Exploration Run — 2026-12-27T01:53:00.686036+00:00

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
  SPY: 8535 rows
  QQQ: 6993 rows
  IWM: 6685 rows
  GLD: 5560 rows
  TLT: 6142 rows
  HYG: 4960 rows
  LQD: 6142 rows
  IEF: 6142 rows
  SHY: 6142 rows
  AAPL: 11602 rows
  MSFT: 10276 rows
  NVDA: 7025 rows
  EURUSD=X: 5986 rows
  GBPUSD=X: 5999 rows
  USDJPY=X: 7820 rows
  AUDUSD=X: 5363 rows
  BTC-USD: 4484 rows
  ETH-USD: 3335 rows
  SOL-USD: 2452 rows
  DOGE-USD: 3335 rows
  CL_F: 6614 rows
  GC_F: 6606 rows
  HG_F: 6610 rows
  NG_F: 6611 rows
  SI_F: 6607 rows
  VIX: 9317 rows
  VIX3M: 5144 rows
  VXX: 2242 rows
  SPX: 24849 rows
  ES_F: 6633 rows
  IWC: 5374 rows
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
import os, sys
os.makedirs('data/cache/funding', exist_ok=True)
sys.path.insert(0, 'tools')
import unblock_rules as u
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    # Refresh and MERGE into the cache. A single fapi page holds only 500
    # prints (~5.5 months); overwriting the cache with it dropped CR-08's
    # earlier trades (panel freshness regression 2026-12-18).
    try:
        _, total, new = u.refresh_funding(sym)
        print(f'  {sym}: {total} prints ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} FAILED: {e} (existing cache kept)')
for sym in ['BTCUSDT']:
    try:
        _, total, new = u.refresh_klines(sym, '8h')
        print(f'  {sym} 8h klines: {total} bars ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} 8h klines FAILED: {e} (existing cache kept)')

TIMEOUT after 60s

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1652 mean=  -0.0385 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.8104 t=  3.06 pf= 3.89 wr= 66.7
  CM-05  COMMODITY n= 171 mean=    1.815 t=  3.27 pf= 1.89 wr= 57.9
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 168 mean=   1.2245 t=  0.76 pf= 1.37 wr= 50.6
  CM-12  COMMODITY n= 602 mean=  -0.5407 t= -1.09 pf= 0.68 wr= 46.7
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 118 mean=  -0.3535 t=  -1.9 pf= 0.61 wr= 44.9
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0863 t= -1.05 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 351 mean=   0.0157 t=  0.11 pf= 1.02 wr= 51.9
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15197 mean=  -0.0682 t= -3.93 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6502 mean=   0.0843 t=  1.49 pf= 1.11 wr= 47.2
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  58 mean=  -1.6437 t= -0.71 pf= 0.77 wr= 39.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n= 217 mean=   0.7511 t=  1.62 pf= 1.36 wr= 55.8
  BD-02  BOND      n= 106 mean=  -0.2263 t= -0.65 pf= 0.84 wr= 45.3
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
engulfing_bull             EQUITY      1024   +0.439   +0.109   -0.170    0.34   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    980   +0.828   +0.299   -0.120   0.284   True WEAK        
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
# 1 top3_mom126_skip21_hold42    n= 768 mean= +1.7075% t=  6.73 pf= 1.91 wr= 62.9%
# 2 top3_mom231_skip0_hold42     n= 756 mean= +1.6029% t=  6.32 pf= 1.84 wr= 62.7%
# 3 top3_mom126_skip0_hold42     n= 771 mean= +1.5895% t=  6.18 pf= 1.81 wr= 61.9%
# 4 top3_mom231_skip21_hold42    n= 753 mean= +1.5569% t=  6.17 pf= 1.81 wr= 62.5%
# 5 top3_mom63_skip0_hold42      n= 780 mean= +1.5133% t=  6.10 pf= 1.79 wr= 62.6%
# 6 top3_mom63_skip21_hold42     n= 777 mean= +1.5140% t=  6.06 pf= 1.79 wr= 62.7%
# 7 top2_mom231_skip21_hold42    n= 502 mean= +1.5925% t=  5.39 pf= 1.87 wr= 62.0%
# 8 top2_mom231_skip0_hold42     n= 504 mean= +1.5221% t=  5.03 pf= 1.79 wr= 61.5%
# 9 top2_mom63_skip21_hold42     n= 518 mean= +1.4507% t=  4.75 pf= 1.75 wr= 61.2%
#10 top2_mom126_skip0_hold42     n= 514 mean= +1.4646% t=  4.63 pf= 1.73 wr= 61.1%
#11 top2_mom126_skip21_hold42    n= 512 mean= +1.4188% t=  4.48 pf=  1.7 wr= 59.8%
#12 top2_mom63_skip0_hold42      n= 520 mean= +1.3217% t=  4.46 pf= 1.69 wr= 60.8%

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
in-sample        n=768 mean=+1.7075% t=6.73 pf=1.91
split-half       t1=3.49 (n=384)  t2=6.17 (n=384)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1407% t=0.61 (n=768)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-24)
deflated t       3.85  (after 63 variants)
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
out-of-sample split: 183 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 115 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 1 ledger(s) over a year old: ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 37 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact written (pbo=0.000, n=220, splits=70)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 227 row(s) compared, 23 pair(s) disclosed (5 identical, 0 near-identical, 6 containment, 12 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 97, 'ACCUMULATING': 58, 'BLOCKED_ON_DATA': 34, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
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
  payload closed trades:                 107078
  trade_log.csv rows:                    107078
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      107078 vs 107078
  stamp kinds json/csv:                  intraday 2712/2712  date_only 99469/99469  unknown 4897/4897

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

t basis of the published t: {"clustered": 73, "None": 123, "both": 97, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 3d60ae7936e4fbd9, trade_log 5bd602109cfd94bc

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-25T12:39:42.226221+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
REGRESSION row=FX-02 symbol=EURUSD=X kind=symbol latest_exit 2026-12-25 -> 2026-12-23 (n 130 -> 129)
REGRESSION row=FX-09 symbol=EURUSD=X kind=symbol latest_exit 2026-12-25 -> 2026-12-24 (n 553 -> 553)
REGRESSION row=FX-10 symbol=EURUSD=X kind=symbol latest_exit 2026-12-25 -> 2026-12-24 (n 537 -> 537)
data incident: 1 closed trade(s) lost, 2 re-dated backwards, 3 re-dated forwards (panel advanced), rows FX-02,FX-09,FX-10
  lost     FX-02 EURUSD=X 2026-12-25..2026-12-25 TIME x1
  re-dated FX-09 EURUSD=X entry 2026-12-24 -> 2026-12-23, exit 2026-12-25 -> 2026-12-24
  re-dated FX-10 EURUSD=X entry 2026-12-24 -> 2026-12-24, exit 2026-12-25 -> 2026-12-24
  lost by row: FX-02 x1
  re-dated by row: FX-09 x1
  re-dated by row: FX-10 x1
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 23 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 23 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 23 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 23 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 23 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | XRP-USD_1d.csv |
| AAPL | 11602 | 1980-12-12 | 2026-12-24 | 3 | ohlc | AAPL_1d.csv |
| CL_F | 6614 | 2000-08-23 | 2026-12-24 | 3 | ohlc | CL_F_1d.csv |
| ES_F | 6633 | 2000-09-18 | 2026-12-24 | 3 | ohlc | ES_F_1d.csv |
| GC_F | 6606 | 2000-08-30 | 2026-12-24 | 3 | ohlc | GC_F_1d.csv |
| GLD | 5560 | 2004-11-18 | 2026-12-24 | 3 | ohlc | GLD_1d.csv |
| HG_F | 6610 | 2000-08-30 | 2026-12-24 | 3 | ohlc | HG_F_1d.csv |
| HYG | 4960 | 2007-04-11 | 2026-12-24 | 3 | ohlc | HYG_1d.csv |
| IEF | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | IEF_1d.csv |
| IWC | 5374 | 2005-08-16 | 2026-12-24 | 3 | ohlc | IWC_1d.csv |
| IWM | 6685 | 2000-05-26 | 2026-12-24 | 3 | ohlc | IWM_1d.csv |
| LQD | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | LQD_1d.csv |
| MSFT | 10276 | 1986-03-13 | 2026-12-24 | 3 | ohlc | MSFT_1d.csv |
| NG_F | 6611 | 2000-08-30 | 2026-12-24 | 3 | ohlc | NG_F_1d.csv |
| NVDA | 7025 | 1999-01-22 | 2026-12-24 | 3 | ohlc | NVDA_1d.csv |
| QQQ | 6993 | 1999-03-10 | 2026-12-24 | 3 | ohlc | QQQ_1d.csv |
| SHY | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | SHY_1d.csv |
| SI_F | 6607 | 2000-08-30 | 2026-12-24 | 3 | ohlc | SI_F_1d.csv |
| SPX | 24849 | 1928-01-23 | 2026-12-24 | 3 | ohlc | SPX_1d.csv |
| SPY | 8535 | 1993-01-29 | 2026-12-24 | 3 | ohlc | SPY_1d.csv |
| TLT | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | TLT_1d.csv |
| VIX | 9317 | 1990-01-02 | 2026-12-24 | 3 | ohlc | VIX_1d.csv |
| VIX3M | 5144 | 2006-07-17 | 2026-12-24 | 3 | ohlc | VIX3M_1d.csv |
| VXX | 2242 | 2018-01-25 | 2026-12-24 | 3 | ohlc | VXX_1d.csv |
| EURUSD=X | 5986 | 2003-12-01 | 2026-12-25 | 2 | ohlc | EURUSD=X_1d.csv |
| USDJPY=X | 7820 | 1996-10-30 | 2026-12-25 | 2 | ohlc | USDJPY=X_1d.csv |
| AUDUSD=X | 5363 | 2006-05-16 | 2026-12-26 | 1 | ohlc | AUDUSD=X_1d.csv |
| GBPUSD=X | 5999 | 2003-12-01 | 2026-12-26 | 1 | ohlc | GBPUSD=X_1d.csv |
| BTC-USD | 4484 | 2014-09-17 | 2026-12-27 | 0 | ohlc | BTC-USD_1d.csv |
| DOGE-USD | 3335 | 2017-11-09 | 2026-12-27 | 0 | ohlc | DOGE-USD_1d.csv |
| ETH-USD | 3335 | 2017-11-09 | 2026-12-27 | 0 | ohlc | ETH-USD_1d.csv |
| SOL-USD | 2452 | 2020-04-10 | 2026-12-27 | 0 | ohlc | SOL-USD_1d.csv |

panel newest bar: 2026-12-27
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
FAIL: 3 latest-exit regression(s) across 3 row(s) [FX-02, FX-09, FX-10] - a regen may not publish a shorter history (see docs/strategy_hub/panel_freshness.json)
FAILED (exit 1)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 97, 'ACCUMULATING': 58, 'BLOCKED_ON_DATA': 34, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17716 mean=  3.7411 t=   5.0
  EQUITY     n=13180 mean=   1.279 t= 10.73
  ETF        n=16051 mean=  0.6528 t=  9.15
  FOREX      n=19494 mean= -0.0164 t= -0.58
  COMMODITY  n= 4245 mean=  0.5931 t=  2.12
  BOND       n= 5978 mean=  0.0537 t=   1.5
  FUTURES    n=24249 mean=  0.0857 t=  2.52
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1235 mean=  0.2087 t=  0.81

### Data incident — panel freshness (not an off-by-one)
verdict: REGRESSION  |  previous: git:HEAD (2026-12-25T12:39:42.226221+00:00)  |  current: 2026-12-27T02:09:33.535284+00:00
1 closed trade(s) lost, 2 re-dated backwards, 3 re-dated forwards (panel advanced)
  lost by row: FX-02 x1
  re-dated by row: FX-09 x1, FX-10 x1
  FX-02 EURUSD=X: latest exit 2026-12-25 -> 2026-12-23 (symbol, n 130 -> 129)
  FX-09 EURUSD=X: latest exit 2026-12-25 -> 2026-12-24 (symbol, n 553 -> 553)
  FX-10 EURUSD=X: latest exit 2026-12-25 -> 2026-12-24 (symbol, n 537 -> 537)
  LOST      FX-02 EURUSD=X 2026-12-25..2026-12-25 TIME x1
  RE-DATED  FX-09 EURUSD=X entry 2026-12-24 -> 2026-12-23, exit 2026-12-25 -> 2026-12-24
  RE-DATED  FX-10 EURUSD=X entry 2026-12-24 -> 2026-12-24, exit 2026-12-25 -> 2026-12-24

--- Run complete at 2026-12-27T02:10:11.736564+00:00 ---

**RUN FAILED — panel freshness: a row's latest exit moved backwards. This regen must not be published as a fresh hub; see docs/strategy_hub/panel_freshness.json and the section above.**
# Strategy Exploration Run — 2026-12-27T13:24:34.126958+00:00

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
  SPY: 8535 rows
  QQQ: 6993 rows
  IWM: 6685 rows
  GLD: 5560 rows
  TLT: 6142 rows
  HYG: 4960 rows
  LQD: 6142 rows
  IEF: 6142 rows
  SHY: 6142 rows
  AAPL: 11602 rows
  MSFT: 10276 rows
  NVDA: 7025 rows
  EURUSD=X: 5986 rows
  GBPUSD=X: 5999 rows
  USDJPY=X: 7820 rows
  AUDUSD=X: 5363 rows
  BTC-USD: 4485 rows
  ETH-USD: 3336 rows
  SOL-USD: 2453 rows
  DOGE-USD: 3336 rows
  CL_F: 6614 rows
  GC_F: 6606 rows
  HG_F: 6610 rows
  NG_F: 6611 rows
  SI_F: 6607 rows
  VIX: 9317 rows
  VIX3M: 5144 rows
  VXX: 2242 rows
  SPX: 24849 rows
  ES_F: 6633 rows
  IWC: 5374 rows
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
import os, sys
os.makedirs('data/cache/funding', exist_ok=True)
sys.path.insert(0, 'tools')
import unblock_rules as u
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    # Refresh and MERGE into the cache. A single fapi page holds only 500
    # prints (~5.5 months); overwriting the cache with it dropped CR-08's
    # earlier trades (panel freshness regression 2026-12-18).
    try:
        _, total, new = u.refresh_funding(sym)
        print(f'  {sym}: {total} prints ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} FAILED: {e} (existing cache kept)')
for sym in ['BTCUSDT']:
    try:
        _, total, new = u.refresh_klines(sym, '8h')
        print(f'  {sym} 8h klines: {total} bars ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} 8h klines FAILED: {e} (existing cache kept)')

TIMEOUT after 60s

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1652 mean=  -0.0385 t= -1.84 pf= 0.89 wr= 48.1
  CM-03  COMMODITY n=  27 mean=  16.8104 t=  3.06 pf= 3.89 wr= 66.7
  CM-05  COMMODITY n= 171 mean=   1.8203 t=  3.28 pf= 1.89 wr= 57.9
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 168 mean=   1.2267 t=  0.76 pf= 1.37 wr= 50.6
  CM-12  COMMODITY n= 602 mean=  -0.5407 t= -1.09 pf= 0.68 wr= 46.7
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 118 mean=  -0.3535 t=  -1.9 pf= 0.61 wr= 44.9
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0863 t= -1.05 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 351 mean=   0.0157 t=  0.11 pf= 1.02 wr= 51.9
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15197 mean=  -0.0682 t= -3.93 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6502 mean=   0.0844 t=  1.49 pf= 1.11 wr= 47.2
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  58 mean=  -1.6437 t= -0.71 pf= 0.77 wr= 39.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n= 217 mean=   0.7511 t=  1.62 pf= 1.36 wr= 55.8
  BD-02  BOND      n= 106 mean=  -0.2263 t= -0.65 pf= 0.84 wr= 45.3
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
engulfing_bull             EQUITY      1024   +0.439   +0.109   -0.170    0.34   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    980   +0.828   +0.300   -0.120   0.284   True WEAK        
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
# 1 top3_mom126_skip21_hold42    n= 768 mean= +1.7075% t=  6.73 pf= 1.91 wr= 62.9%
# 2 top3_mom231_skip0_hold42     n= 756 mean= +1.6029% t=  6.32 pf= 1.84 wr= 62.7%
# 3 top3_mom126_skip0_hold42     n= 771 mean= +1.5895% t=  6.18 pf= 1.81 wr= 61.9%
# 4 top3_mom231_skip21_hold42    n= 753 mean= +1.5569% t=  6.17 pf= 1.81 wr= 62.5%
# 5 top3_mom63_skip0_hold42      n= 780 mean= +1.5133% t=  6.10 pf= 1.79 wr= 62.6%
# 6 top3_mom63_skip21_hold42     n= 777 mean= +1.5140% t=  6.06 pf= 1.79 wr= 62.7%
# 7 top2_mom231_skip21_hold42    n= 502 mean= +1.5925% t=  5.39 pf= 1.87 wr= 62.0%
# 8 top2_mom231_skip0_hold42     n= 504 mean= +1.5221% t=  5.03 pf= 1.79 wr= 61.5%
# 9 top2_mom63_skip21_hold42     n= 518 mean= +1.4507% t=  4.75 pf= 1.75 wr= 61.2%
#10 top2_mom126_skip0_hold42     n= 514 mean= +1.4646% t=  4.63 pf= 1.73 wr= 61.1%
#11 top2_mom126_skip21_hold42    n= 512 mean= +1.4188% t=  4.48 pf=  1.7 wr= 59.8%
#12 top2_mom63_skip0_hold42      n= 520 mean= +1.3217% t=  4.46 pf= 1.69 wr= 60.8%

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
in-sample        n=768 mean=+1.7075% t=6.73 pf=1.91
split-half       t1=3.49 (n=384)  t2=6.17 (n=384)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1407% t=0.61 (n=768)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-24)
deflated t       3.85  (after 63 variants)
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
out-of-sample split: 183 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 115 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 1 ledger(s) over a year old: ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 37 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact written (pbo=0.000, n=220, splits=70)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 227 row(s) compared, 23 pair(s) disclosed (5 identical, 0 near-identical, 6 containment, 12 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 97, 'ACCUMULATING': 58, 'BLOCKED_ON_DATA': 34, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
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
  payload closed trades:                 107078
  trade_log.csv rows:                    107078
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      107078 vs 107078
  stamp kinds json/csv:                  intraday 2712/2712  date_only 99469/99469  unknown 4897/4897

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

t basis of the published t: {"clustered": 73, "None": 123, "both": 97, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 1886bae75f18b297, trade_log fec46b6e92e0fa49

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-25T12:39:42.226221+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
REGRESSION row=FX-02 symbol=EURUSD=X kind=symbol latest_exit 2026-12-25 -> 2026-12-23 (n 130 -> 129)
REGRESSION row=FX-09 symbol=EURUSD=X kind=symbol latest_exit 2026-12-25 -> 2026-12-24 (n 553 -> 553)
REGRESSION row=FX-10 symbol=EURUSD=X kind=symbol latest_exit 2026-12-25 -> 2026-12-24 (n 537 -> 537)
data incident: 1 closed trade(s) lost, 2 re-dated backwards, 3 re-dated forwards (panel advanced), rows FX-02,FX-09,FX-10
  lost     FX-02 EURUSD=X 2026-12-25..2026-12-25 TIME x1
  re-dated FX-09 EURUSD=X entry 2026-12-24 -> 2026-12-23, exit 2026-12-25 -> 2026-12-24
  re-dated FX-10 EURUSD=X entry 2026-12-24 -> 2026-12-24, exit 2026-12-25 -> 2026-12-24
  lost by row: FX-02 x1
  re-dated by row: FX-09 x1
  re-dated by row: FX-10 x1
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 23 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 23 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 23 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 23 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 23 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | XRP-USD_1d.csv |
| AAPL | 11602 | 1980-12-12 | 2026-12-24 | 3 | ohlc | AAPL_1d.csv |
| CL_F | 6614 | 2000-08-23 | 2026-12-24 | 3 | ohlc | CL_F_1d.csv |
| ES_F | 6633 | 2000-09-18 | 2026-12-24 | 3 | ohlc | ES_F_1d.csv |
| GC_F | 6606 | 2000-08-30 | 2026-12-24 | 3 | ohlc | GC_F_1d.csv |
| GLD | 5560 | 2004-11-18 | 2026-12-24 | 3 | ohlc | GLD_1d.csv |
| HG_F | 6610 | 2000-08-30 | 2026-12-24 | 3 | ohlc | HG_F_1d.csv |
| HYG | 4960 | 2007-04-11 | 2026-12-24 | 3 | ohlc | HYG_1d.csv |
| IEF | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | IEF_1d.csv |
| IWC | 5374 | 2005-08-16 | 2026-12-24 | 3 | ohlc | IWC_1d.csv |
| IWM | 6685 | 2000-05-26 | 2026-12-24 | 3 | ohlc | IWM_1d.csv |
| LQD | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | LQD_1d.csv |
| MSFT | 10276 | 1986-03-13 | 2026-12-24 | 3 | ohlc | MSFT_1d.csv |
| NG_F | 6611 | 2000-08-30 | 2026-12-24 | 3 | ohlc | NG_F_1d.csv |
| NVDA | 7025 | 1999-01-22 | 2026-12-24 | 3 | ohlc | NVDA_1d.csv |
| QQQ | 6993 | 1999-03-10 | 2026-12-24 | 3 | ohlc | QQQ_1d.csv |
| SHY | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | SHY_1d.csv |
| SI_F | 6607 | 2000-08-30 | 2026-12-24 | 3 | ohlc | SI_F_1d.csv |
| SPX | 24849 | 1928-01-23 | 2026-12-24 | 3 | ohlc | SPX_1d.csv |
| SPY | 8535 | 1993-01-29 | 2026-12-24 | 3 | ohlc | SPY_1d.csv |
| TLT | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | TLT_1d.csv |
| VIX | 9317 | 1990-01-02 | 2026-12-24 | 3 | ohlc | VIX_1d.csv |
| VIX3M | 5144 | 2006-07-17 | 2026-12-24 | 3 | ohlc | VIX3M_1d.csv |
| VXX | 2242 | 2018-01-25 | 2026-12-24 | 3 | ohlc | VXX_1d.csv |
| EURUSD=X | 5986 | 2003-12-01 | 2026-12-25 | 2 | ohlc | EURUSD=X_1d.csv |
| USDJPY=X | 7820 | 1996-10-30 | 2026-12-25 | 2 | ohlc | USDJPY=X_1d.csv |
| AUDUSD=X | 5363 | 2006-05-16 | 2026-12-27 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4485 | 2014-09-17 | 2026-12-27 | 0 | ohlc | BTC-USD_1d.csv |
| DOGE-USD | 3336 | 2017-11-09 | 2026-12-27 | 0 | ohlc | DOGE-USD_1d.csv |
| ETH-USD | 3336 | 2017-11-09 | 2026-12-27 | 0 | ohlc | ETH-USD_1d.csv |
| GBPUSD=X | 5999 | 2003-12-01 | 2026-12-27 | 0 | ohlc | GBPUSD=X_1d.csv |
| SOL-USD | 2453 | 2020-04-10 | 2026-12-27 | 0 | ohlc | SOL-USD_1d.csv |

panel newest bar: 2026-12-27
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
wrote docs/strategy_hub/panel_freshness.json
FAIL: 3 latest-exit regression(s) across 3 row(s) [FX-02, FX-09, FX-10] - a regen may not publish a shorter history (see docs/strategy_hub/panel_freshness.json)
FAILED (exit 1)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 97, 'ACCUMULATING': 58, 'BLOCKED_ON_DATA': 34, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17716 mean=  3.7411 t=   5.0
  EQUITY     n=13180 mean=   1.279 t= 10.73
  ETF        n=16051 mean=  0.6529 t=  9.15
  FOREX      n=19494 mean= -0.0164 t= -0.58
  COMMODITY  n= 4245 mean=  0.5934 t=  2.12
  BOND       n= 5978 mean=  0.0537 t=   1.5
  FUTURES    n=24249 mean=  0.0858 t=  2.52
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1235 mean=  0.2087 t=  0.81

### Data incident — panel freshness (not an off-by-one)
verdict: REGRESSION  |  previous: git:HEAD (2026-12-25T12:39:42.226221+00:00)  |  current: 2026-12-27T13:47:19.835708+00:00
1 closed trade(s) lost, 2 re-dated backwards, 3 re-dated forwards (panel advanced)
  lost by row: FX-02 x1
  re-dated by row: FX-09 x1, FX-10 x1
  FX-02 EURUSD=X: latest exit 2026-12-25 -> 2026-12-23 (symbol, n 130 -> 129)
  FX-09 EURUSD=X: latest exit 2026-12-25 -> 2026-12-24 (symbol, n 553 -> 553)
  FX-10 EURUSD=X: latest exit 2026-12-25 -> 2026-12-24 (symbol, n 537 -> 537)
  LOST      FX-02 EURUSD=X 2026-12-25..2026-12-25 TIME x1
  RE-DATED  FX-09 EURUSD=X entry 2026-12-24 -> 2026-12-23, exit 2026-12-25 -> 2026-12-24
  RE-DATED  FX-10 EURUSD=X entry 2026-12-24 -> 2026-12-24, exit 2026-12-25 -> 2026-12-24

--- Run complete at 2026-12-27T13:48:15.444317+00:00 ---

**RUN FAILED — panel freshness: a row's latest exit moved backwards. This regen must not be published as a fresh hub; see docs/strategy_hub/panel_freshness.json and the section above.**
# Strategy Exploration Run — 2026-12-27T16:28:39.054036+00:00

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
            # A trailing null close is a MISSING BAR, not a shorter history: the reader
            # (registry_measure.frame -> astype(float).dropna()) drops it, trades that
            # already closed get re-dated backwards and the freshness gate freezes the
            # WHOLE board (issue #2846, 2026-12-27: EURUSD=X's 12-25 bar had no close).
            # Repair it from the same day's last intraday close; the gate stays the judge.
            try:
                import sys as _sys
                _sys.path.insert(0, 'tools')
                from panel_tail_repair import repair_panel_tail
                d = repair_panel_tail(d, sym, yf, name=name)
            except Exception as _e:
                print(f'  {name}: tail repair skipped: {_e}')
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
  SPY: 8535 rows
  QQQ: 6993 rows
  IWM: 6685 rows
  GLD: 5560 rows
  TLT: 6142 rows
  HYG: 4960 rows
  LQD: 6142 rows
  IEF: 6142 rows
  SHY: 6142 rows
  AAPL: 11602 rows
  MSFT: 10276 rows
  NVDA: 7025 rows
  EURUSD=X: repaired null close on 2026-12-25 -> 1.070435 (last intraday close of that day)
  EURUSD=X: 5986 rows
  GBPUSD=X: WARNING null close at 2026-12-25 is not at the tail - left as served (the reader drops it and later bars shift a day)
  GBPUSD=X: 5999 rows
  USDJPY=X: repaired null close on 2026-12-25 -> 161.800003 (last intraday close of that day)
  USDJPY=X: 7820 rows
  AUDUSD=X: WARNING null close at 2026-12-25 is not at the tail - left as served (the reader drops it and later bars shift a day)
  AUDUSD=X: 5363 rows
  BTC-USD: 4485 rows
  ETH-USD: 3336 rows
  SOL-USD: 2453 rows
  DOGE-USD: 3336 rows
  CL_F: 6614 rows
  GC_F: 6606 rows
  HG_F: 6610 rows
  NG_F: 6611 rows
  SI_F: 6607 rows
  VIX: 9317 rows
  VIX3M: 5144 rows
  VXX: 2242 rows
  SPX: 24849 rows
  ES_F: 6633 rows
  IWC: 5374 rows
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
import os, sys
os.makedirs('data/cache/funding', exist_ok=True)
sys.path.insert(0, 'tools')
import unblock_rules as u
for sym in ['BTCUSDT','ETHUSDT','SOLUSDT']:
    # Refresh and MERGE into the cache. A single fapi page holds only 500
    # prints (~5.5 months); overwriting the cache with it dropped CR-08's
    # earlier trades (panel freshness regression 2026-12-18).
    try:
        _, total, new = u.refresh_funding(sym)
        print(f'  {sym}: {total} prints ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} FAILED: {e} (existing cache kept)')
for sym in ['BTCUSDT']:
    try:
        _, total, new = u.refresh_klines(sym, '8h')
        print(f'  {sym} 8h klines: {total} bars ({new} refreshed)')
    except Exception as e:
        print(f'  {sym} 8h klines FAILED: {e} (existing cache kept)')

TIMEOUT after 60s

## 2. Registry measurement
--- registry_measure.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/registry_measure.py
  FX-10  FOREX     n=1652 mean=  -0.0383 t= -1.83 pf= 0.89 wr= 48.2
  CM-03  COMMODITY n=  27 mean=  16.8104 t=  3.06 pf= 3.89 wr= 66.7
  CM-05  COMMODITY n= 171 mean=   1.8203 t=  3.28 pf= 1.89 wr= 57.9
  CM-07  COMMODITY n=  83 mean=   0.9352 t=  1.09 pf= 1.41 wr= 50.6
  CM-09  COMMODITY n= 168 mean=   1.2267 t=  0.76 pf= 1.37 wr= 50.6
  CM-12  COMMODITY n= 602 mean=  -0.5407 t= -1.09 pf= 0.68 wr= 46.7
  BD-01  BOND      n= 118 mean=     -0.1 t= -0.26 pf= 0.89 wr= 20.3
  BD-03  BOND      n= 118 mean=  -0.3535 t=  -1.9 pf= 0.61 wr= 44.9
  BD-05  BOND      n=  48 mean=  -0.8396 t= -1.76 pf= 0.51 wr= 33.3
  BD-06  BOND      n= 293 mean=  -0.0863 t= -1.05 pf= 0.85 wr= 44.7
  BD-07  BOND      n= 351 mean=   0.0157 t=  0.11 pf= 1.02 wr= 51.9
  BD-09  BOND      n= 108 mean=  -0.2604 t= -1.43 pf= 0.56 wr= 43.5
  MC-08  MEMECOIN  n= 162 mean=   0.8629 t=  0.94 pf= 1.22 wr= 57.4
  MC-09  MEMECOIN  n=   1 mean= -53.2468 t=  None pf=  0.0 wr=  0.0
  FU-01  FUTURES   n=15197 mean=  -0.0682 t= -3.93 pf= 0.91 wr= 46.3
  FU-05  FUTURES   n=6502 mean=   0.0844 t=  1.49 pf= 1.11 wr= 47.2
  FU-06  FUTURES   n=1818 mean=   0.2096 t=  1.97 pf= 1.14 wr= 52.2
  OP-07  OPTIONS   n=  58 mean=  -1.6437 t= -0.71 pf= 0.77 wr= 39.7
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/research/theory_lab/registry_daily_ledger.json
wrote /home/runner/work/findtorontoevents_antigravity.ca/findtorontoevents_antigravity.ca/docs/strategy_hub/submissions/buffy_registry_daily.json
OK (exit 0)

## 3. Previously-blocked rules on free feeds
--- unblock_rules.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/unblock_rules.py
CR-01  CRYPTO    n=   0 mean=     None t=  None pf= None wr= None
  CR-08  CRYPTO    n= 217 mean=   0.7511 t=  1.62 pf= 1.36 wr= 55.8
  BD-02  BOND      n= 106 mean=  -0.2263 t= -0.65 pf= 0.84 wr= 45.3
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
engulfing_bull             EQUITY      1024   +0.439   +0.109   -0.170    0.34   True WEAK        
cci_extreme                ETF          571   +0.386   +0.180   -0.080   0.331   True WEAK        
dual_momentum_12_1         COMMODITY    980   +0.828   +0.300   -0.120   0.284   True WEAK        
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
# 1 top3_mom126_skip21_hold42    n= 768 mean= +1.7075% t=  6.73 pf= 1.91 wr= 62.9%
# 2 top3_mom231_skip0_hold42     n= 756 mean= +1.6029% t=  6.32 pf= 1.84 wr= 62.7%
# 3 top3_mom126_skip0_hold42     n= 771 mean= +1.5895% t=  6.18 pf= 1.81 wr= 61.9%
# 4 top3_mom231_skip21_hold42    n= 753 mean= +1.5569% t=  6.17 pf= 1.81 wr= 62.5%
# 5 top3_mom63_skip0_hold42      n= 780 mean= +1.5133% t=  6.10 pf= 1.79 wr= 62.6%
# 6 top3_mom63_skip21_hold42     n= 777 mean= +1.5140% t=  6.06 pf= 1.79 wr= 62.7%
# 7 top2_mom231_skip21_hold42    n= 502 mean= +1.5925% t=  5.39 pf= 1.87 wr= 62.0%
# 8 top2_mom231_skip0_hold42     n= 504 mean= +1.5221% t=  5.03 pf= 1.79 wr= 61.5%
# 9 top2_mom63_skip21_hold42     n= 518 mean= +1.4507% t=  4.75 pf= 1.75 wr= 61.2%
#10 top2_mom126_skip0_hold42     n= 514 mean= +1.4646% t=  4.63 pf= 1.73 wr= 61.1%
#11 top2_mom126_skip21_hold42    n= 512 mean= +1.4188% t=  4.48 pf=  1.7 wr= 59.8%
#12 top2_mom63_skip0_hold42      n= 520 mean= +1.3217% t=  4.46 pf= 1.69 wr= 60.8%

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
in-sample        n=768 mean=+1.7075% t=6.73 pf=1.91
split-half       t1=3.49 (n=384)  t2=6.17 (n=384)
walk-forward     n=540 mean=1.3953% t=5.04 (train 2y / test 1y)
vs SPY hold      excess=0.1407% t=0.61 (n=768)
risk-adjusted    momentum sharpe=0.46 maxDD=-59.8% vs SPY sharpe=0.46 maxDD=-56.5%  (1993-12-29..2026-12-24)
deflated t       3.85  (after 63 variants)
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
out-of-sample split: 183 rules checked
oos provenance: 21 row(s) carry a submitted block superseded by the gated split; 1 submitted-only; 115 row(s) recorded why they have no gated holdout
retired 8 stale ledger(s): tips_breakeven, carry_roll_down, post_pump_distribution, Long TLT when RSI<30 and above SMA200, 5d hold, Copper/gold ratio 60d z-score mean-reversion (30d hold), Treasury duration momentum: TLT-IEF 20d return spread >1% -> long TLT/short IEF 10d
flagged 1 ledger(s) over a year old: ta_candle_vcp_break_h10
code links: 88 row(s) relinked, 37 row(s) retagged from the registry BLOCKED table
re-minted evidence.dsr on 1 row(s) after the final ledger transform
code links: every code_path resolves to a file in this repo
pbo cscv artifact written (pbo=0.000, n=220, splits=70)
pbo gate: 6 row(s) capped at OBSERVE (pbo above 0.05 x6)
falsifier default applied to 1 row(s) that shipped a caveat at n>=100
price-identity quarantine: 4 row(s) held out of evidence (ET-05, FU-04, HERMES-CRYPTO-VOLTREND20, R13_meme_rev)
ledger twins: 227 row(s) compared, 23 pair(s) disclosed (5 identical, 0 near-identical, 6 containment, 12 overlap; 2 cross-class); 11 row(s) without a symbol excluded from pairing
published 7 class benchmark panel(s): BTC-USD_1d.csv, ES_F_1d.csv, EURUSD_X_1d.csv, GLD_1d.csv, IWC_1d.csv, SPY_1d.csv, TLT_1d.csv
296 strategies from 52 agent(s)
status: {'ELIMINATED': 97, 'ACCUMULATING': 58, 'BLOCKED_ON_DATA': 34, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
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
  payload closed trades:                 107079
  trade_log.csv rows:                    107079
  missing from the CSV:                  0 trade(s) across 0 row(s)
  duplicated trade_ids in the CSV:       0
  timestamp_view total vs CSV rows:      107079 vs 107079
  stamp kinds json/csv:                  intraday 2712/2712  date_only 99470/99470  unknown 4897/4897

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

t basis of the published t: {"clustered": 73, "None": 123, "both": 97, "iid": 3}
rows whose t_source label disagrees with the basis that reproduced it: 2
DRIFT rows whose clustered stats are unreproducible because the ledger has no dates: 6
refreshed manifest snapshot: hub_json 475bf7207081af43, trade_log fc3ca8d60a697c43

CANARY FAILED: 38 DRIFT + 0 NO_LEDGER rows do not reconcile with the hub's own ledger
FAILED (exit 2)

## 6c. Panel freshness (max exit must never move backwards)
--- panel_freshness_gate.py ---
$ /opt/hostedtoolcache/Python/3.11.18/x64/bin/python3 tools/panel_freshness_gate.py --current docs/strategy_hub/strategies_hub.json --previous git:HEAD --panel-dir data/cache/hub_scan --table-out docs/strategy_hub/panel_freshness.json
panel-freshness: previous=git:HEAD (2026-12-25T12:39:42.226221+00:00) current=docs/strategy_hub/strategies_hub.json (296 rows), 296 row(s) compared
data incident: 0 closed trade(s) lost, 0 re-dated backwards, 3 re-dated forwards (panel advanced), rows -
| symbol | rows | first | last | sessions behind | convention | file |
|---|---:|---|---|---:|---|---|
| ADA-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | ADA-USD_1d.csv |
| AGG | 5834 | 2003-09-29 | 2026-12-04 | 23 | ohlc | AGG_1d.csv |
| AVAX-USD | 2267 | 2020-07-13 | 2026-12-04 | 23 | ohlc | AVAX-USD_1d.csv |
| BNB-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | BNB-USD_1d.csv |
| COPX | 4184 | 2010-04-20 | 2026-12-04 | 23 | ohlc | COPX_1d.csv |
| DBA | 5011 | 2007-01-05 | 2026-12-04 | 23 | ohlc | DBA_1d.csv |
| LINK-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | LINK-USD_1d.csv |
| LTC-USD | 4462 | 2014-09-17 | 2026-12-04 | 23 | ohlc | LTC-USD_1d.csv |
| XRP-USD | 3313 | 2017-11-09 | 2026-12-04 | 23 | ohlc | XRP-USD_1d.csv |
| AAPL | 11602 | 1980-12-12 | 2026-12-24 | 3 | ohlc | AAPL_1d.csv |
| CL_F | 6614 | 2000-08-23 | 2026-12-24 | 3 | ohlc | CL_F_1d.csv |
| ES_F | 6633 | 2000-09-18 | 2026-12-24 | 3 | ohlc | ES_F_1d.csv |
| GC_F | 6606 | 2000-08-30 | 2026-12-24 | 3 | ohlc | GC_F_1d.csv |
| GLD | 5560 | 2004-11-18 | 2026-12-24 | 3 | ohlc | GLD_1d.csv |
| HG_F | 6610 | 2000-08-30 | 2026-12-24 | 3 | ohlc | HG_F_1d.csv |
| HYG | 4960 | 2007-04-11 | 2026-12-24 | 3 | ohlc | HYG_1d.csv |
| IEF | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | IEF_1d.csv |
| IWC | 5374 | 2005-08-16 | 2026-12-24 | 3 | ohlc | IWC_1d.csv |
| IWM | 6685 | 2000-05-26 | 2026-12-24 | 3 | ohlc | IWM_1d.csv |
| LQD | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | LQD_1d.csv |
| MSFT | 10276 | 1986-03-13 | 2026-12-24 | 3 | ohlc | MSFT_1d.csv |
| NG_F | 6611 | 2000-08-30 | 2026-12-24 | 3 | ohlc | NG_F_1d.csv |
| NVDA | 7025 | 1999-01-22 | 2026-12-24 | 3 | ohlc | NVDA_1d.csv |
| QQQ | 6993 | 1999-03-10 | 2026-12-24 | 3 | ohlc | QQQ_1d.csv |
| SHY | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | SHY_1d.csv |
| SI_F | 6607 | 2000-08-30 | 2026-12-24 | 3 | ohlc | SI_F_1d.csv |
| SPX | 24849 | 1928-01-23 | 2026-12-24 | 3 | ohlc | SPX_1d.csv |
| SPY | 8535 | 1993-01-29 | 2026-12-24 | 3 | ohlc | SPY_1d.csv |
| TLT | 6142 | 2002-07-30 | 2026-12-24 | 3 | ohlc | TLT_1d.csv |
| VIX | 9317 | 1990-01-02 | 2026-12-24 | 3 | ohlc | VIX_1d.csv |
| VIX3M | 5144 | 2006-07-17 | 2026-12-24 | 3 | ohlc | VIX3M_1d.csv |
| VXX | 2242 | 2018-01-25 | 2026-12-24 | 3 | ohlc | VXX_1d.csv |
| EURUSD=X | 5986 | 2003-12-01 | 2026-12-25 | 2 | ohlc | EURUSD=X_1d.csv |
| USDJPY=X | 7820 | 1996-10-30 | 2026-12-25 | 2 | ohlc | USDJPY=X_1d.csv |
| AUDUSD=X | 5363 | 2006-05-16 | 2026-12-27 | 0 | ohlc | AUDUSD=X_1d.csv |
| BTC-USD | 4485 | 2014-09-17 | 2026-12-27 | 0 | ohlc | BTC-USD_1d.csv |
| DOGE-USD | 3336 | 2017-11-09 | 2026-12-27 | 0 | ohlc | DOGE-USD_1d.csv |
| ETH-USD | 3336 | 2017-11-09 | 2026-12-27 | 0 | ohlc | ETH-USD_1d.csv |
| GBPUSD=X | 5999 | 2003-12-01 | 2026-12-27 | 0 | ohlc | GBPUSD=X_1d.csv |
| SOL-USD | 2453 | 2020-04-10 | 2026-12-27 | 0 | ohlc | SOL-USD_1d.csv |

panel newest bar: 2026-12-27
no panel file (289 symbol(s) the hub trades): ABEV, ACB, ACHR, ACN, ACP, ADAUSDT, ADBE, AEMD, AIRI, AKBA, AMAT, AMC ...
panel warning: AUDUSD=X: AUDUSD=X_1d.csv has 1 row(s) with a null close - the reader drops them, so its last USABLE bar is earlier than 2026-12-27
panel warning: GBPUSD=X: GBPUSD=X_1d.csv has 1 row(s) with a null close - the reader drops them, so its last USABLE bar is earlier than 2026-12-27
wrote docs/strategy_hub/panel_freshness.json
PASS: every row's latest exit is >= the previous regen's
OK (exit 0)

## 7. Summary
Total strategies: 296
Status breakdown: {'ELIMINATED': 97, 'ACCUMULATING': 58, 'BLOCKED_ON_DATA': 34, 'OBSERVE': 72, 'GATE': 4, 'CANDIDATE': 19, 'QUARANTINED': 4, 'RETIRED': 8}
Class performance:
  CRYPTO     n=17716 mean=  3.7411 t=   5.0
  EQUITY     n=13180 mean=   1.279 t= 10.73
  ETF        n=16051 mean=  0.6529 t=  9.15
  FOREX      n=19495 mean= -0.0163 t= -0.58
  COMMODITY  n= 4245 mean=  0.5934 t=  2.12
  BOND       n= 5978 mean=  0.0537 t=   1.5
  FUTURES    n=24249 mean=  0.0858 t=  2.52
  PENNY      n= 4165 mean=  0.5631 t=  2.78
  MEMECOIN   n=  618 mean=  3.9934 t=  3.41
  OPTIONS    n= 1235 mean=  0.2087 t=  0.81

### Data incident — panel freshness (not an off-by-one)
verdict: PASS  |  previous: git:HEAD (2026-12-25T12:39:42.226221+00:00)  |  current: 2026-12-27T16:42:59.071144+00:00
0 closed trade(s) lost, 0 re-dated backwards, 3 re-dated forwards (panel advanced)
  panel warning: AUDUSD=X: AUDUSD=X_1d.csv has 1 row(s) with a null close - the reader drops them, so its last USABLE bar is earlier than 2026-12-27
  panel warning: GBPUSD=X: GBPUSD=X_1d.csv has 1 row(s) with a null close - the reader drops them, so its last USABLE bar is earlier than 2026-12-27

--- Run complete at 2026-12-27T16:43:37.800472+00:00 ---
