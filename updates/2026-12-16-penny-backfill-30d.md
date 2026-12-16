# PENNY_STOCK 30-day outcome backfill (2026-12-16)

## What was broken
The hourly outcome resolver only reads the latest penny report
(`findstocks/portfolio2/data/penny_picks_latest.json`). Daily reports
overwrite the file, so picks that never touched TP/SL before the next report
were never resolved and never reached `alpha_engine/data/closed_picks.json`.
Result: 0 PENNY_STOCK rows in closed_picks despite picks dating back to
2026-11-16.

## What changed
- New tool `tools/backfill_penny_outcomes.py`. It replays the git history of
  the report for the last N days (`--days 30`), keeps the latest commit per
  report date, normalises picks with the resolver's own `_load_penny_picks`
  schema (id `penny_<SYMBOL>_<YYYY-MM-DD>`), replays daily yfinance bars with
  the resolver's `_fetch_yfinance_ohlc_window` + `_scan_ohlc_for_touch`, and
  appends resolved rows to `alpha_engine/data/closed_picks.json` (idempotent).
  Statuses: `resolved`, `no_touch`, `no_bars`, `scale_mismatch`, `implausible`,
  `invalid`.
- Price-scale guard: a gapped fill with `abs(pnl_pct) > 1.0` is rejected as
  `scale_mismatch` (`reason=gapped_fill_outside_band`). The existing ratio
  guard (`ratio > 10.0`) also rejects.
- New offline tests `tests/test_backfill_penny_outcomes.py` (7 tests).

## Verification
`python tools/backfill_penny_outcomes.py --days 30` (exit 0):
since=2026-11-16 reports=18 picks=360 resolved=85 (tp=6 sl=79) no_touch=260
scale_mismatch=15 added=85.

`closed_picks.json`: 2256 -> 2341 rows, 85 PENNY_STOCK rows, all unique ids,
max pnl_pct = 0.31383 (NXDR), 8 gapped rows, 0 CYPH rows.

All 15 rejected picks are CYPH. The report lists CYPH at ~1.39-2.05, but
yfinance bars for that window are ~8-20 (e.g. 2026-12-16 close 8.55). This is
a price-scale mismatch between the report and the market data, not a trade.
Before the guard, 7 CYPH rows were recorded as fake TP wins of +776% to
+897%. They are now skipped.

Test run:
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_backfill_penny_outcomes.py -q -o addopts="" -p no:cacheprovider`

## Notes
- Live PHP `penny_stock_picks.php` returns `DB connection failed`, so git
  history of the local report is the source of truth.
- The CYPH report price mismatch itself is not fixed here; it needs a check of
  the upstream penny report source.
