# CRYPTO Family Panel — gates_audit4

Engine: `research/hermes_edge_lab/gates_audit4/crypto_family_engine.py` (hub-identical: signal at close t, entry open t+1, one position per leg, stop-first tie-break, time exit at close after 7 sessions, cost 5 bps per side per leg).

- Cached daily OHLCV universe (hub_scan): BTC-USD, ETH-USD, SOL-USD, DOGE-USD (all last date 2026-12-04). top-10 cap = universe size = 4 (no other crypto daily OHLCV caches exist in repo: Kimi klines span 2025-02..2026-02 only; funding_history ohlc_*USDT are BTC/ETH/SOL alternatives).
- IS: 2019-01-01..2023-12-31; OOS: 2024-01-01..2026-12-04 (split on entry date)
- Signal at close of month-end session t; entry at OPEN of t+1; exit at close of 7th session; long-only; one position per leg; no stop; cost 5 bps/side/leg (10 bps round trip per closed trade).
- Realized vol = std(daily log ret) over trailing 20 sessions (min 15). K2 momentum = 0.5*(close[t]/close[t-7]-1) + 0.5*(close[t]/close[t-30]-1).
- Metrics: n = closed trades; t = t_cl (entry-date clustered); PF on net PnL; OOS-net = mean net %/trade in OOS; maxDD = max drawdown % of compounded net equity.

## CRYPTO-K1

- Verdict: **ACCUMULATING**
- n=364, mean net %/trade=5.47456755529113 (IS), t_cl=2.3303813843211447, PF=1.9128909408984416, maxDD%=96.58014105687147
- OOS: n=140, mean net%=-1.1034061234452004, t_cl=-0.7422175409662031
- IS: n=224, mean net%=5.47456755529113, t_cl=2.988041948088257
- Method: vol-parity top-10 by inverse realized vol; monthly-rebalanced; 7-session holds; universe = cached daily OHLCV BTC/ETH/SOL/DOGE (token-10 cap = universe size = 4); signal at close of month-end session t, entry at open of t+1, exit close of 7th session, long-only, one position per leg, no stop; cost 5 bps/side/leg (10 bps RT); realized vol = std(log ret, trailing 20d, min 15d); momentum = 0.5*ret7 + 0.5*ret30.
- Cache files: /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/BTC-USD_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/ETH-USD_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/SOL-USD_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/DOGE-USD_1d.csv

## CRYPTO-K2

- Verdict: **ACCUMULATING**
- n=363, mean net %/trade=5.550224583458451 (IS), t_cl=2.3675069890234237, PF=1.9316413010189228, maxDD%=96.58014105687147
- OOS: n=140, mean net%=-1.1034061234452004, t_cl=-0.7422175409662031
- IS: n=223, mean net%=5.550224583458451, t_cl=3.032056844206642
- Method: 7d/30d momentum cross-sectional rank of top-10; vol-targeted; monthly-rebalanced; 7-session holds; universe = cached daily OHLCV BTC/ETH/SOL/DOGE (token-10 cap = universe size = 4); signal at close of month-end session t, entry at open of t+1, exit close of 7th session, long-only, one position per leg, no stop; cost 5 bps/side/leg (10 bps RT); realized vol = std(log ret, trailing 20d, min 15d); momentum = 0.5*ret7 + 0.5*ret30.
- Cache files: /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/BTC-USD_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/ETH-USD_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/SOL-USD_1d.csv, /home/eaguiar2015/findtorontoevents_antigravity.ca/data/cache/hub_scan/DOGE-USD_1d.csv
