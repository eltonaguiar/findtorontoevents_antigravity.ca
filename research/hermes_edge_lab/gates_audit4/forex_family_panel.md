# FOREX Family Panel — gates_audit4

Engine: `research/hermes_edge_lab/gates_audit4/forex_family_engine.py` (hub-identical: signal at close t, entry open t+1, one position at a time, stop-first tie-break, time exit at close after 21 sessions, cost 5 bps per side per leg).

- Last data date: 2026-12-04 (cached hub_scan FX dailies + FRED DFF)
- IS: 2019-01-01..2023-12-31; OOS: 2024-01-01..2026-12-04 (split on entry date)
- FX convention: spot-only, USD-per-base (USD_IS_BASE pairs inverted); price-only PnL; no swap/funding accrual; cost 5 bps/side/leg (10 bps round trip per leg).
- Metrics: n = closed trades; t = t_cl (entry-date clustered); PF on net PnL; OOS-net = mean net %/trade in OOS; maxDD = max drawdown % of compounded net equity.

## F1 — G10 carry (long high-carry vs short low-carry basket, 21-session hold) — **BLOCKED**

Per-pair interest-rate differentials are **not in cache** (only USD FRED rates: `data/cache/fred/DFF.csv`, DGS*). The hub's own FX carry row `FX-01 carry_long_high_yield` is `BLOCKED_ON_DATA` for exactly this reason. G10 pair spot cache verified present under `data/cache/hub_scan/`. Carry cannot be ranked without rate differentials; no downloads/fabrication allowed -> BLOCKED.

## F2_momentum12_1_PPP_value_composite

- Verdict: **ELIMINATED**
- n=98, mean net %/trade=, t_cl=-0.8196796972322163, PF=0.7964289794555126, maxDD%=15.58399293060643
- OOS: n=35, mean net%=-0.20849845803784836, t_cl=-1.1848908645647998
- IS: n=63, mean net%=-0.021886694718935975, t_cl=-0.1598035907640745
- Method: composite = x-sectional z(12/1 momentum: close[t-21]/close[t-252]-1) + z(PPP value proxy: -zscore(log spot vs trailing 1260-session mean)); LONG top-ranked ccy / SHORT bottom-ranked ccy; 21-session hold; no stop; 5bps/side/leg.
- Cache files: /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/EURUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/GBPUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/AUDUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/NZDUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDJPY=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDCHF=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDCAD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDSEK=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDNOK=X_1d.csv

## F3_vol_targeted_long_USD_high_carry_regime_gated

- Verdict: **ACCUMULATING**
- n=36, mean net %/trade=, t_cl=1.2699047174044895, PF=1.723993187957392, maxDD%=7.496589517685617
- OOS: n=2, mean net%=2.621003321760739, t_cl=2.9432266940154
- IS: n=34, mean net%=0.45290414010773583, t_cl=0.9664925083007556
- Method: LONG USD vs equal-weight G10 basket when high-carry regime proxy true (DFF > trailing 252d median); vol-scaled position (scale 0.08/rv21d, clip 0.25-3.0); 21-session hold; no stop; 5bps/side/leg.
- Cache files: /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/EURUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/GBPUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/AUDUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/NZDUSD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDJPY=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDCHF=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDCAD=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDSEK=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/USDNOK=X_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/fred/DFF.csv
