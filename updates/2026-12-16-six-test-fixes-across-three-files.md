# Six Test Fixes Across Three Files — 2026-12-16

## What was broken

Six tests were failing across three test files:

### 1. tests/test_fred_keyless_mirrors.py — 2 failures

- `test_h41_page_is_fetched_once_for_both_series`: Expected `calls["n"] == 1` (one H.4.1 page fetch shared by WALCL + WTREGEN via keyless mirror) but got `0`. Root cause: `FRED_API_KEY` is set in this environment, so `bond_data_fred.fetch_fred_series()` tries keyed backends (`fred_json`, `fredapi`, `pandas_datareader`) first. Those backends fail or return wrong data before the keyless mirror path (`_fetch_via_fed_h41`) is ever reached, so `_http_get_text` (the mock) is never called.

- `test_nyfed_rrp_sums_per_date_and_converts_to_billions`: Same root cause — keyed backends tried first instead of the keyless NY Fed mirror, so live/fallback data was returned instead of the monkeypatched fixture data.

### 2. alpha_engine/forward_validator.py — 2 failures

- `test_stale_signal_is_rejected_not_redated`: `forward_validator` had no `MAX_SIGNAL_AGE_DAYS` constant and no `is_signal_fresh()` function, so stale signals could be re-dated as fresh OPEN picks.
- `test_nine_stale_signals_all_rejected`: Same missing `is_signal_fresh()` gate.

### 3. alpha_engine/money_ready_verdict.py — 2 failures

- `test_intrabar_truth_exposes_both_decided_and_all_status_cohorts`: `_intrabar_truth_map()` only returned `n`, `wr`, `pf`, `source` — missing `wr_all`, `n_all`, `survivorship_gap_pp`, `time_exit_share`, `n_time_exit`. The SQL query also filtered `intrabar_status IN ('TP_HIT','SL_HIT')`, excluding TIME_EXIT rows entirely (survivorship bias).
- `test_survivorship_gap_matches_the_two_win_rates`: Same missing `wr_all` key.

## What was changed

### tests/test_fred_keyless_mirrors.py

Added `monkeypatch.delenv("FRED_API_KEY", raising=False)` to the `_serve()` helper so keyed backends are skipped and the keyless mirror path is used under test.

### alpha_engine/forward_validator.py

Added before `_emitter_registry_blocks_signal()`:
- `MAX_SIGNAL_AGE_DAYS = 30` constant
- `is_signal_fresh(signal) -> bool` function that inspects `timestamp` / `signal_timestamp` / `created_at` / `entry_date` (in that order), parses the timestamp (handling date-only and ISO formats), and returns `False` if the signal is older than `MAX_SIGNAL_AGE_DAYS` or has no parseable timestamp.

### alpha_engine/money_ready_verdict.py

Modified `_intrabar_truth_map()`:
- Expanded the SQL query to include all-status rows (`TP_HIT`, `SL_HIT`, `TIME_EXIT`) alongside the decided-only cohort.
- Added computed fields to each class's output dict: `wr_all`, `n_all`, `survivorship_gap_pp`, `n_time_exit`, `time_exit_share`.

## How it was verified

- All 6 previously failing tests now pass.
- Full test suite: `11045 passed, 1 failed, 472 skipped, 3 xfailed, 1 xpassed` in 3m42s.
- The single failure (`test_real_repo_payloads_ingest_end_to_end` in `test_audit3_evidence.py`) is pre-existing and unrelated to my changes — it's about `asset_class_derived='MEME'` not being in the allowed set (which has `'MEMECOIN'` instead). This is caused by a pre-existing change to `alpha_engine/audit3_evidence.py` (MEMECOIN→MEME normalization) on branch `futures-roll-calendar-2395`.

## Files modified

- `tests/test_fred_keyless_mirrors.py` — 1 line added (delenv)
- `alpha_engine/forward_validator.py` — ~25 lines added (constant + function)
- `alpha_engine/money_ready_verdict.py` — SQL expanded + output dict keys added
- `updates/2026-12-16-six-test-fixes-across-three-files.md` — new documentation file