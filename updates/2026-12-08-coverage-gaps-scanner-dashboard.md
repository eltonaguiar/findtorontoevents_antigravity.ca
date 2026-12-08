# Coverage gaps: scanner.py and dashboard_generator.py helpers

**Date:** 2026-12-08
**Type:** tests (no production code changed)
**Follows:** `updates/2026-12-08-ci-coverage-ratchet.md` (the ratchet merged in #1636)

## What was uncovered

`alpha_engine/scanner.py` (5,349 lines) and `audit_trail/dashboard_generator.py`
(19,168 lines) are the two largest modules feeding every published pick, and neither had a
single unit test on its pure helpers. The check that found this:

```
grep -rln "_sanitize_for_json\|_pick_pnl_pct\|_summarize_big_movers\|_concentration_summary_from_active\|get_strategy_allowed_regimes\|_compute_rsi_raw" tests/
```

— no file. They are only ever exercised as scripts, at whatever granularity the end-to-end
run happens to hit.

That matters because these helpers decide what consumers see:

| helper | what a silent change would do |
|---|---|
| `_sanitize_for_json` | `json.dump` starts emitting bare `NaN`/`Infinity` — invalid JSON for every reader |
| `_pick_pnl_pct` | a pick stops counting as a big mover, or an `inf` leaks in from a zero entry price |
| `_normalize_symbol` | `BTC-USD` and `BTCUSDT` become two rows instead of one |
| `get_strategy_allowed_regimes` | a strategy is allowed in no regime, or every one |
| `_compute_rsi_raw` | too-short history reads as "overbought" instead of the documented neutral 50 |
| `_compute_payload_lag_seconds` | a naive/aware timestamp mix raises `TypeError` inside payload generation |

## What was added

`tests/test_scanner_dashboard_helpers.py` — **19 passed, 1 xfailed**. Pure functions only:
no network, no DB, no fixtures beyond what the modules already import.

Notable assertions, each chosen because it is a failure mode rather than a restatement:

- `_sanitize_for_json` replaces `NaN`, `+inf`, `-inf` with `None`, walks nested lists/dicts,
  **drops `_raw_*` keys** (pandas objects that cannot round-trip), and unwraps numpy scalars
  via `.item()` — including `np.float64("nan")` → `None`.
- `_compute_rsi_raw` returns exactly `50.0` on too-short history, saturates above 95 / below 5
  on one-way series, and returns a non-NaN float on a flat series.
- `_pick_pnl_pct` prefers explicit percentage keys over price arithmetic, parses string
  numbers, and returns `None` — never `inf` — when `entry_price` is 0.
- `_summarize_big_movers` filters below the threshold, tags `active`/`closed` cohorts, and
  returns empty *dicts* (not `None`) for rollups with no entries.

## A real defect found while writing them

`_concentration_summary_from_active()` upper-cases symbols but **never calls
`_normalize_symbol()`**, which sits ~200 lines below it for exactly this purpose. So
`BTC-USD`, `BTC/USD` and `BTCUSDT` are three separate buckets, and the top-symbol share the
dashboard publishes is **lower than the real concentration**.

It is recorded as an `xfail` in this file rather than silently pinned as correct — the test
names the fix and turns into an XPASS (delete the marker) once the helper normalises before
bucketing. I did not change the code: that would alter a published dashboard figure, which is
a decision for the owner, not a side effect of adding tests.

## Honest measurement

```
coverage run --source=alpha_engine.scanner,audit_trail.dashboard_generator \
  -m pytest tests/test_scanner_dashboard_helpers.py
  alpha_engine/scanner.py                3241   2954      9%
  audit_trail/dashboard_generator.py     8578   8065      6%

control (a test file that never imports these modules): "No data was collected"
```

So the file moves both modules from *not imported at all* to 9% / 6%. **Most of those lines
are import-time module body**, not helper logic, and the repo-wide ratchet baseline is 8.22%
of ~446,638 lines. Roughly a hundred newly-covered helper lines does **not** move 8.22% by a
measurable step, so this PR deliberately does **not** call `coverage_ratchet.py --update`: a
baseline bump has to be earned by a CI-measured run, not asserted locally.

To raise the baseline honestly, the next step is coverage of a *large* unit — a full
`scanner.scan()` path with stubbed market data — not more leaf helpers.

## Verification

```
python3 -m pytest tests/test_scanner_dashboard_helpers.py -q
19 passed, 1 xfailed
```
