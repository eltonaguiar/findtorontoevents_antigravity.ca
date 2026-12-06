# intrabar_resolution lane — root cause of the 11.3 h idle window (2026-12-06)

**Question asked:** why has the `intrabar_resolution` lane been idle 11.3 hours — did no picks
qualify, or did the writer stop?

**Answer: neither. The writer ran, loaded 245 eligible rows, and resolved zero of them.** It was
starved of OHLCV, not of candidates. Four rows did resolve at 06:57:34Z (from the 06:23Z run), so
the lane was never stopped — only down to a trickle.

## Evidence

`tools/db_freshness_check.py` at 06:09Z graded the lane YELLOW at 678.7 min (11.3 h), last
`intrabar_resolved_at` = 2026-12-05 18:50, 5,451 decisive rows.

Every scheduled `audit-dashboard.yml` fire in the window **succeeded** — 2026-12-05 21:14Z,
2026-12-06 00:38Z, 03:18Z (plus 06:23Z in progress) — so the step was not skipped, cancelled or
failed. The step's own log (run 47602605427, job 145934003670) is unambiguous:

```
[reresolve-signal] loaded 245 replayable at_signal_outcomes rows (window=90d, only_unresolved=True)
  CRYPTO     0  ...  no_data=205  bad_geom=11
  EQUITY     0  ...  no_data=6    bad_geom=0
  (blank)    0  ...  no_data=7    bad_geom=6
  COMMODITY  0  ...  no_data=0    bad_geom=2
  FOREX      0  ...  no_data=0    bad_geom=7
  MEMECOIN   0  ...  no_data=1    bad_geom=0
```

No `[APPLY] writing …` line, because the update list was empty. The 21:48Z run the evening before
was the same: 240 loaded, 0 resolved.

### Bucketing the 243-row backlog with the resolver's own semantics

Re-running `valid_geometry` + `normalize_symbol` + the exact window query over the backlog (the
resolver normalises `ALGO-USD → ALGOUSDT`, so raw-symbol probes lie):

| Bucket | Rows |
|---|---|
| Coverage ended before entry (bars exist, but all older than the pick) | 143 (133 CRYPTO) |
| Symbol present in **no** OHLCV table | 57 |
| Corrupt TP/SL geometry (correctly rejected) | 26 |
| Symbol found in the **other** table (asset_class mislabelled) | 17 |
| **Bars available but unresolved (a real resolver bug)** | **0** |

Zero rows in the last bucket matters: the resolver is not dropping work it could do.

### Why the bars are missing

- `crypto_ohlcv` newest bar 2026-12-06 05:00 — but only **94 of 333** symbols had a bar in the last
  24 h. `CKBUSDT` (4,320 bars) ends **2026-06-10**, `EURUSDT` **2026-10-24**, `EULUSDT`
  **2026-08-04**. Cause: the refresher only covered `--top-symbols 150` by `trading_picks` volume,
  so long-tail symbols fell out of the universe while picks kept closing on them.
- `stock_ohlcv` newest bar 2026-12-04 23:00 is **not** staleness — 2026-12-06 is a Sunday and the
  last equity session was Friday. Those equity rows resolve on Monday, which is why the retry
  semantics below matter.
- 17 rows carry `asset_class='CRYPTO'` on symbols like `GLD`, `IEF`, `VTI`, `META`, `ES=F`,
  `NQ=F`, `HE=F`, `ZW=F`, `NZDUSD=X`. They were queried against `crypto_ohlcv`, matched nothing,
  and their bars sit in `stock_ohlcv` the whole time.

### Why it stayed quiet so long

Two compounding silences:

1. A row that cannot resolve was **never stamped**, so it was re-selected on every run forever and
   permanently occupied the `--max 500` budget instead of yielding to fresh rows.
2. The workflow invokes the tool with `|| echo "intrabar reresolve warning (non-fatal)"`, and the
   tool exits 0 after a zero-resolution run — so GitHub showed a green job.

## What changed

`tools/reresolve_intrabar_signal_outcomes.py`
- New additive columns `intrabar_attempted_at` / `intrabar_skip_reason` (created idempotently by the
  existing `ensure_shadow_columns`). Attempted-but-unresolvable rows are stamped, and the selection
  query skips them for `--retry-hours` (default 6). **`intrabar_resolved_at` is never written for a
  skip** — that column is the freshness signal, so stamping skips there would fake a green lane.
- `fetch_ohlcv()` falls back to the other OHLCV table when the class-preferred one is empty, which
  resolves the 17 mislabelled rows.
- A zero-resolution run now prints a loud `[WARN] resolved 0 of N … Reasons: {…}` with the usual
  causes, instead of exiting clean.

`tools/refresh_crypto_ohlcv.py` + `.github/workflows/crypto-ohlcv-refresh.yml`
- New `--include-unresolved N`: unions in symbols `at_signal_outcomes` still has no intrabar
  resolution for (currently 140 symbols), so the tail gets bars. Workflow now passes it.

## Verification

- `python3 -m py_compile` on both tools — clean.
- `pytest tests/test_intrabar_skip_backoff.py tests/test_intrabar_resolver.py` — **17 passed**
  (new file pins: retry clause present, `--retry-hours` honoured, dry-run query unfiltered,
  cross-table fallback used only when needed, and the skip UPDATE's SET clause never touches
  `intrabar_resolved_at`).
- `.github/workflows/crypto-ohlcv-refresh.yml` parses; the refresh run line carries
  `--include-unresolved 200`.
- `get_unresolved_symbols()` against the live DB returns 140 symbols, all normalisable to a Binance
  ticker.
- **No production writes were made during this investigation** — every diagnostic was read-only and
  the tool was not run with `--apply`; the hourly job will apply the new behaviour after merge.

## Also fixed here: the pre-commit scanner crashed on non-UTF-8 blobs

Found while verifying this change. `tools/scan_credentials_git.py::run()` called
`subprocess.run(..., text=True)` with no error handler, so `git show :<path>` on a staged
non-UTF-8 artefact raised `UnicodeDecodeError` and the pre-commit hook died — **no commit in the
repository could be made** until the hook was bypassed. Reproduced on 2026-12-06 while merging
`origin/main` into the asset-class normalization branch. Fix: `errors="replace"` (replacement
characters cannot spell a secret, so nothing is widened; the scan only stops aborting). Pinned by
`tests/test_scan_credentials_utf8.py`.

## Expected effect

- The 17 mislabelled rows resolve on the next run.
- The 26 bad-geometry rows leave the queue permanently (stamped, retried only every 6 h).
- The 140-symbol tail starts accruing bars from the next crypto refresh, unblocking the 133
  coverage-ended rows (subject to each symbol still being listed on Binance).
- Equity/ETF rows opened after Friday's close resolve after Monday's session, as they should.
