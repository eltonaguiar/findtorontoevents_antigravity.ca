# Futures unblock — patch-ready note

Run: T4 local-data paper backtest (no downloads). Data: resampled DAILY bars from local 15m
CSVs (`findtorontoevents_repo/docs/strategy_hub/futures_intraday/{CLF,ESF,GCF,NQF}_15m.csv`)
→ `fte_repo/data/futures_daily/{cl,es,gc,nq}_daily.csv`. Window: **2026-10-30..2026-12-04** (30 sessions).
Universe: CL, ES, GC, NQ. Cost: 6 bps round trip (hub FUTURES convention, `cost_bps_rt`).

## Hub rows affected
Two strategies map to hub rows; the summary JSONs below are the paper backtests:

### FU-05 · gap_fill (registry: 0.5% gap, fade at open, cover next open)
Current hub status: `ACCUMULATING` (has hub_scan evidence, n=6487). This task adds an independent
local/paper backtest — **no status change** (required_n=100 unmet; falsifier not evaluable at n<100).
- n_trades=8, mean_net_pct=-0.789, t_stat=-2.39, pf=0.19, win_pct=12.5%, max_dd_pct=-6.169
Trades: 8 (see `results/futures_gap_fill.json`).

### FU-06 · trend_vol_filter (long-only: Close>SMA(10) AND vol10<running median)
Current hub status: `ACCUMULATING` (hub_scan evidence, n=1818). Same note — **no status change**.
- n_trades=4, mean_net_pct=-1.5837, t_stat=-4.1271, pf=0.0, win_pct=0.0%, max_dd_pct=-6.1946
Trades: 4 (see `results/futures_trend_vol_filter.json`).

## Patch actions (if parent wants these in the hub)
- Option A (append): for FU-05 / FU-06, add an `evidence.paper_backtest` block with
  `{n, mean_net_pct, t, pf, window, trades}` copied from the two result JSONs; leave `status` as-is.
- Option B (replace evidence source): set `evidence` = these local runs if hub_scan panel is out of
  scope; keep `status=ACCUMULATING` (n << 100).

## Genuinely BLOCKED_ON_DATA futures rows — NOT changed by this task
The 4 rows blocked on a missing feed (option-chain/intraday; not reproducible from local 15m CSVs):
- FU-07 breadth_divergence, FU-08 event_drift, FU-09 time_of_day, FU-10 calendar_roll_yield.
These stay `BLOCKED_ON_DATA`; this task does not claim to unblock them.

## Honesty notes
- n is tiny (8 and 4 trades) because the local window is only 30 sessions (~5-6 weeks).
  Neither strategy clears the hub's n=100 required_n; both net-negative here; report as computed,
  no padding.
- gap_fill used gap threshold 0.5% (registry form). trend_vol_filter used N=10 SMA and 10d
  return-std < running median (200d registry form not computable on 30 sessions).
