# GHA Tracker: Fix Preamble-Only Log Capture (40.8% Blind Spot) (2026-12-08)

## What was broken
Bulk log extraction across all 422 active workflows (4,203 jobs) revealed that **1,714 / 4,203 jobs (40.8%)** stored only a 600–1,000 byte `system.txt` runner startup preamble with zero step output:
1. `tools/gha_job_tracker.py` (`extract_logs`) grouped zip members only by `member.split("/", 1)[0]`, so when a job's folder contained only `<job>/system.txt` and the real step log sat at top-level `<n>_<job>.txt`, it discarded `<n>_<job>.txt` and wrote only the 600 B preamble.
2. `run_is_fresh()` checked only `log_path IS NOT NULL`, permanently freezing preamble-only jobs as "already collected" so subsequent passes never retried them.

## What changed
- `tools/gha_job_tracker.py` (`extract_logs`): when a job directory has no step files other than `system.txt` (or is absent), fall back to the top-level `<n>_<job>.txt` combined log member.
- `tools/gha_job_tracker.py` (`run_is_fresh`): treat completed jobs with `log_bytes <= 1024` and non-empty `steps` as incomplete (not fresh) so the next pass re-fetches them.
- `tests/test_gha_job_tracker_cache.py`: added regression tests for both the preamble-only freshness gate and the top-level `<n>_<job>.txt` zip fallback.

## Verification
- `python -m pytest tests/test_gha_job_tracker.py tests/test_gha_job_tracker_cache.py` — all tests pass.
