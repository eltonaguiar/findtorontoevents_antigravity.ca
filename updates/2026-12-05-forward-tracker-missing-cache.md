# Forward tracker: cache guard + yfinance fetch (ledger sync no longer dies on a missing CSV)

**Date:** 2026-12-05
**Files:** `tools/forward_tracker.py`, `.github/workflows/forward-benchmark-ledger.yml`,
`.github/workflows/fetch-movies-v3.yml` (separate defect, same triage pass)
**Tests:** `tests/test_forward_tracker_cache.py` (9, offline)
**Report:** `reports/GHA_FAILURE_TRIAGE_2026-12-05.md`

## What was broken

`Forward Benchmark Ledger Refresh (Daily)` failed at `Sync pre-registered forward ledger`:

```
FileNotFoundError: .../data/cache/hub_scan/NVDA_1d.csv
```

`data/cache/hub_scan/` is a local artifact. Only 10 CSVs there are tracked, none of them
a symbol `build()` replays, and `git log` shows `NVDA_1d.csv` has never existed in this
repo. `build("N01")` reads NVDA/MSFT/AAPL/SPY/QQQ, so the step can only pass on a machine
whose cache is already populated — a fresh runner always fails.

## What changed

- `ensure_cache()` at the start of `main()`: for the 18 symbols `build()` replays,
  download missing daily bars with yfinance and write the
  `Date,open,high,low,close,volume` shape `load_daily()` reads.
- `load_daily()` returns `None` when a symbol still has no cache, with a named warning;
  every builder skips it. One absent symbol no longer fails the ledger.
- `yfinance` added to the workflow install line (`requests pandas` → `requests pandas
  yfinance`).
- `fetch-movies-v3.yml`: cron `3 7 * * *` → `3 9 * * *` because 07:0x UTC is inside the
  shared host's nightly MySQL window that returned `[1045]` on three consecutive runs
  while runs outside it succeeded (details in the triage report).

## Verification

```
$ /usr/bin/python3 -m pytest tests/test_forward_tracker_cache.py -q
9 passed in 0.29s
```

Covered: missing cache → `None` + warning; present cache loads with the five expected
columns; `GC=F` resolves by history length (the panel holds both `GC=F_1d.csv` and the sanitised `GC_F_1d.csv`; downloads are written to the ticker-as-is spelling); `ensure_cache(fetch=False)` reports survivors without
touching the network; fetch downloads only missing symbols and its output is readable by
`load_daily()`; a failed download is reported and other symbols still proceed; absent
yfinance degrades with a warning; `build("N01")` with a 2-of-5 cache returns 2 replays;
`N05`/`N06`/`N07` return `[]` when their inputs are absent.

## Workflow-level proof

Run 47531726374 proved the sync step: `cached NVDA: 7011 daily bars` and every other
symbol fetched, VIX/VIX3M the only gaps (fixed with `YF_TICKER` in #1475 — yfinance has
no "VIX", the series are `^VIX`/`^VIX3M`). That run then failed one step later on
`AttributeError: module 'forward_tracker' has no attribute 'load_plan'`, a latent bug in
`build_forward_clock.py` that the cache failure had hidden; also fixed in #1475.

Run 47535153630 is the end-to-end proof — **completed success**:

```
  cached NVDA: 7011 daily bars
wrote .../audit_dashboard/data/forward_clock.json: 4 strategies, 13 ledger rows, 11/152 windows
  resolution: daily 1811 | hourly 473 (sub-day windows recovered, previously excluded)
```
