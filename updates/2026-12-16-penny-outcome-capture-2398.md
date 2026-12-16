# #2398 — PENNY_STOCK outcome capture wired into the resolver (2026-12-16)

Paper only, no capital.

## What was broken

- The daily penny engine `scripts/penny_stock_picks.py` writes picks to the PHP API
  (`findstocks/portfolio2/api/penny_stock_picks.php`, table `penny_picks`) and saves
  the same picks to `findstocks/portfolio2/data/penny_picks_latest.json`.
- No Python reader touched either store. `alpha_engine/outcome_resolver.py` never
  loaded penny picks, and `_NON_CRYPTO_CATEGORIES` did not list PENNY. So PENNY_STOCK
  picks had no outcome rows in `alpha_engine/data/closed_picks.json` (567 picks, 0 outcomes).
- `_resolve_asset_class` passed `MEME`/`PENNY`/`CHEAP_STOCK` through unchanged, so
  aliases split one class into two buckets (MEME vs MEMECOIN was the reported case).

## What changed

File `alpha_engine/outcome_resolver.py`:

1. `_NON_CRYPTO_CATEGORIES` gains `penny`, `penny_stock`, `penny_stocks`, `pennystock`,
   `cheap_stock`, `cheap_stocks`, `etf`.
2. `_resolve_asset_class` maps aliases via `tools.asset_class_canon.canonical_class`
   (`PENNY`/`CHEAP_STOCK` -> `PENNY_STOCK`, `MEME` -> `MEMECOIN`). Read side only.
3. New `PENNY_PICKS_FILE` constant and `_load_penny_picks()`: reads the wrapped daily
   report `{date, top_picks: [...]}`, maps `price -> entry_price`, `take_profit`,
   `stop_loss`, sets `asset_class = category = PENNY_STOCK`, `source_system = strategy =
   penny_stock_picks`, `entry_date` from the report date, stable id
   `penny_<SYMBOL>_<date>`. Missing/bad file returns `[]` (never raises).
4. `resolve_active_non_crypto()` appends these picks to its source list and reports
   `penny_loaded`. TP/SL lookup also accepts `tp`/`sl` keys and canonicalises the class.
5. After a non-dry-run write, resolved penny rows are removed from `top_picks` (and
   listed in `resolved_moved_to_closed_picks`) so they do not re-resolve and duplicate
   in `closed_picks.json` on each hourly run.

New test `tests/test_penny_outcome_pipeline_2398.py` (5 tests, offline, fake OHLC):
dummy PENNY pick -> outcome row (class PENNY_STOCK, TP_HIT_REPLAY, pnl 0.30),
resolved pick leaves the report and a second run adds no duplicate, SL_HIT_REPLAY,
label canonicalisation, missing report is empty.

## How it was verified

- `python -m pytest tests/test_penny_outcome_pipeline_2398.py` with plugin autoload off
  (repo-wide autoload breaks on the seleniumbase `--browser` conflict): **5 passed**.
- `python -c "import py_compile; ..."` on the changed file: OK.
- Real dry run on the local report (`resolve_active_non_crypto(dry_run=True)`):
  20 penny picks loaded and checked under `PENNY_STOCK`. 0 resolved because the report
  date is today (2026-12-16, 12:28 UTC) and yfinance returns no bars yet for NIO/GRAB
  from that entry time. Outcomes appear on a later hourly run once bars exist.
  The dry run still wrote `outcome_resolver_log.json`; that change was reverted.

## Still open for #2398

- Writer-level MEMECOIN/MEME backfill across ~107 producer files (not done here).
- The live PHP endpoint returns `DB connection failed` (1045 Access denied), so the
  `penny_picks` table could not be read; the local report is the source used.
- Delisted-name exit prices: Alpha Vantage LISTING_STATUS + TIME_SERIES_DAILY
  compact works keyless for some names (AABA, EIGRQ); Polygon OTC bars exist only
  for OTC-listed symbols (FRCB yes, WLLBQ NOT_FOUND).
