# Audit status — OOS hunt winners (2026-12-04)

Scope: the three submitted strategies (R2 equity best-six-months, R18 crypto monthly
risk-parity momentum, R13 memecoin RSI-reversion). Evidence lives in
`tools/hermes_oos_hunt/evidence_*.jsonl`; drilldown in
`tools/hermes_oos_hunt/results/drilldown_all_picks.csv`.

## What IS auditable (backtest reconstruction)
- Deterministic engine + rules committed (`tools/hermes_oos_hunt/`); rerunning reproduces the identical trade list.
- Every pick has: symbol, side, entry/exit bar dates, entry/exit prices, gross/net %,
  cost (bps rt), hold, rule id.
- `fill_model` column states the modeled fill instant per strategy:
  - R2: US session open 09:30 ET (entry and scheduled exit).
  - R18: Binance daily candle open 00:00 UTC (entry and exit).
  - R13: entry at next candle open 00:00 UTC; exit at candle close 23:59 UTC
    (TP/SL/time-stop evaluated on closes).
- Source data cached per symbol (data/cache/ooshunt/<CLASS>/<SYMBOL>.csv) with last-bar
  dates verified.
- Hub recomputes stats from the submitted trade rows (n/mean/t/PF) — statuses assigned
  by the hub generator, not hand-set.

## What is NOT auditable (execution truth)
- Timestamps are MODELED bar-open/close instants, not exchange-confirmed fills. There is
  no live/forward book, broker record, or fill confirmation chain for any of these trades.
- Daily-bar granularity only: intraday path within a bar is unobservable (no tick/1m
  data). A daily bar normalized to midnight UTC displays as 19:00 EST the previous day —
  that is a candle-open instant, not a trade time (fixed in v2 drilldown).
- No tie-break/TP-SL gap-fill policy recorded per bracket (these strategies exit by
  close-based rules, not intrabar brackets; if any future variant uses brackets, the
  bracket geometry must be recorded).
- Memecoin slippage is unvalidated; 40 bps rt is an assumption, not a fill cost.

## Bottom line
Auditable = yes for *backtest reconstruction* (every number derivable from committed
code + cached data). Auditable = no for *executed fills* (backtest-only; modeled times,
no broker chain). The hub's trade_log.csv has the same limitation at scale (45,855/46,851
trades are date_only; only 996 carry an intraday clock).
