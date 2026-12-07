# main CI Tests red on 6ff11efb — hrv cache filename + reports pin

**Date:** 2026-12-07
**Scope:** `main` CI (`CI Tests`, `panel-filename-guard`)

## What was broken

`CI Tests` failed on `main` three consecutive times — runs `47737319936` (02:41Z),
`47741726607` (03:20Z) and `47746090001` (03:59Z, `6ff11efba064`) — and
`panel-filename-guard` (`47746090029`) failed on the same commit. Two independent
guards were red for the same commit:

1. **`tests/test_panel_filename_guard.py::test_repository_is_clean`**

   ```
   tools/hrv_ledger_recovery.py:42
       path = os.path.join(CACHE, sym.replace("=", "_").replace("^", "IDX_") + "_1d.csv")
   ```

   `tools/hrv_ledger_recovery.py` (added with the HRV harvest recovery work) builds its
   yfinance cache filename by sanitising the symbol, which is the pattern the guard
   exists to stop: two spellings of one symbol (`EURUSD=X_1d.csv` vs
   `EURUSD_X_1d.csv`) can silently split the history.

   It is not that bug here, though. `CACHE` is the tool's **private** scratch cache
   (`HRV_CACHE`, defaulting to the hermes scratch dir), written and read only by this
   file, and it never holds both spellings of a symbol — so there is nothing to
   resolve. That is the same situation the guard's own allowlist already documents
   for `tools/buyhold_baseline.py`.

2. **`tests/test_reports_json_parseable.py`** — two tests:

   ```
   AssertionError: 474 committed `reports/*.json` artifacts (source: git ls-files), pinned 472
   ```

   Two top-level `reports/*.json` artifacts landed on main without the pin being
   bumped in the same commit. This is the fifth time this has happened; the test's
   own comment names it as the expected failure mode.

## What changed

- `tools/hrv_ledger_recovery.py`: added an inline
  `# panel-filename-ok: private yfinance cache ...` marker on line 42, with the reason
  (private cache, single spelling, nothing to resolve). No behaviour change.
- `tests/test_reports_json_parseable.py`: `PARSED_ARTIFACT_COUNT` 472 → 474, with a
  re-measure note recording how the number was obtained.

## How it was verified

Measured the inventory the same way the test does, rather than by a directory walk:

```
$ git ls-files -z -- ':(glob)reports/*.json' | tr '\0' '\n' | wc -l
474
```

(475 non-recursive entries minus the `intrabar_replay_mega_mutation_20260605.json`
directory, which the test asserts is the only directory-shaped `*.json`.)

```
$ python3 -m pytest tests/test_panel_filename_guard.py tests/test_reports_json_parseable.py -q
30 passed (with the digest tests in the same run)
```

Both guards that were red on `6ff11efba064` pass on this tree.
