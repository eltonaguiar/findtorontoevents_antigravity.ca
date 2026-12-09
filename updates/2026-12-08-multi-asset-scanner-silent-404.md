# Multi-Asset Copytrader Scanner — silent green runs on a dead Yahoo symbol

## What was broken

`.github/workflows/multi-asset-scanner.yml` runs every 30 minutes and has been
**green on every run** while its logs carried errors. Tracker mining of the last
24 successful runs found the same line twice per run — 47 occurrences in total:

```
HTTP Error 404: {"quoteSummary":{"result":null,"error":{"code":"Not Found",
"description":"Quote not found for symbol: FDAX=F"}}}
```

`INDEX_FUTURES` in `copy_trader_intel/multi_asset_copytrader_scraper.py` mapped
`"DAX": "FDAX=F"`. Yahoo does not serve DAX futures: `yf.Ticker("FDAX=F")`
returns an empty frame plus that 404 (verified 2026-12-08; the same failure was
already recorded in `updates/2026-04-16-gha-deep-scan-last-4h.md` and
`docs/NON_CRYPTO_PICK_THRESHOLDS.md` as "non-fatal", so it was documented and
never fixed).

Two things made this invisible:

1. `fetch_ohlcv()` returns `None` on an empty frame, so the DAX entry silently
   dropped out of `data_cache` and every DAX scan produced nothing.
2. Every Python step in the workflow sets `continue-on-error: true`, so even a
   raise would have left the job green. The badge is not evidence the scan ran.

## What changed

`copy_trader_intel/multi_asset_copytrader_scraper.py`:

- `INDEX_FUTURES["DAX"]` → `^GDAXI`. This is already the repo-wide DAX mapping
  (`tools/provenance_resolver.py`, `tools/nonus_breakout_test.py`); it serves the
  DAX cash index, the closest proxy Yahoo carries. Verified: 131 rows over 6mo.
- New `DELISTED_SYMBOLS = {"FDAX=F"}` — dropped from the fetch list up front so a
  dead ticker cannot spam 404s into a green run. Rule recorded in the comment:
  add to it only with a 404/empty-frame check as evidence.
- `fetch_all_data()` now collects symbols that returned no data and emits a job
  annotation: `::warning title=multi-asset-scanner no data::N symbol(s) returned
  no data: ...`. A symbol quietly ceasing to resolve is now clickable in the UI
  instead of buried in stdout.

## Verification

- `python3 -m py_compile copy_trader_intel/multi_asset_copytrader_scraper.py` → OK
- `INDEX_FUTURES["DAX"] == "^GDAXI"`, `"FDAX=F"` absent from all index values
- `fetch_ohlcv("^GDAXI", period="6mo")` → 131 rows (DAX now participates in the
  index-futures scans instead of vanishing)
- `fetch_ohlcv("FDAX=F")` → empty frame + the 404, confirming the ticker is dead
  rather than rate-limited
- Not yet verified: the next cron run (every 30 min) should show zero `FDAX=F`
  lines and no `no data` annotation unless a real symbol breaks.

## Left alone, deliberately

`continue-on-error: true` on the scan steps stays. It is a documented design
choice (a single scanner failing should not discard the other asset classes'
output), and flipping it turns every transient Yahoo hiccup into a red main run.
The swallowed-failure visibility gap is handled at the data layer by the new
annotation instead.
