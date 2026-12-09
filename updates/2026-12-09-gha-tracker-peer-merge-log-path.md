# gha-tracker peer merge no longer blanks `run_jobs.log_path`

**PR:** #1668 (`fix/gha-tracker-log-capture`)
**Date:** 2026-12-09

## What was broken

`tools/gha_tracker_peer_merge.py` merged a peer snapshot with

```sql
INSERT OR REPLACE INTO main.run_jobs (..., log_path, ...)
SELECT ..., NULL, ... FROM peer.run_jobs
```

`INSERT OR REPLACE` **deletes** the existing local row before inserting, and the
`SELECT` forced `log_path` to `NULL` (deliberately: the peer's path points into
the peer's tree, not ours). The delete is the defect. Every 5-minute peer merge
therefore wiped the `log_path` pointer on every job the peer snapshot also held,
while the `.log.gz` files stayed on disk. Measured on `gx10-c9b9`: **0 of 4203**
job rows pointed at **3317** log files that existed, so the GHA health review
reported NO-LOG for workflows whose logs were captured and present.

## What changed

Only one file: `tools/gha_tracker_peer_merge.py`.

`INSERT OR REPLACE` becomes a plain `INSERT ... ON CONFLICT(job_id) DO UPDATE`.
The insert still supplies `NULL` for `log_path` (so a job we did not have starts
without a pointer), but on conflict only the *peer-owned* columns are refreshed:

* refreshed from the peer: `run_id`, `name`, `status`, `conclusion`,
  `steps_failed`, `steps`, `findings`, `attempt`
* kept local, `COALESCE(local, peer)`: `masked_step_failures`, `log_bytes`,
  `log_truncated`
* never touched: `log_path` — it is a local fact about a local file

A local row with a pointer keeps it; a local row without one stays without one
and is left for `gha_job_tracker.py --repair-log-paths` to rebuild from disk.

## Why this PR now contains only that fix

The PR originally carried two changes. The capture half (matching zip members
whose job name contains `/`, which GitHub flattens to `_`) is **already on
`main`** in a later, broader form (`064076702ecd7`, #1674: top-level job logs
plus preamble-only retry). Re-landing the older capture code would regress that.
So this branch was brought onto current `main` and the conflicted
`tools/gha_job_tracker.py` kept `main`'s version; the diff against `main` is now
exactly the peer-merge fix.

## Verification

```
$ python3 -m pytest tests/test_gha_tracker_peer_merge.py tests/test_gha_job_tracker.py \
    tests/test_gha_job_tracker_cache.py tests/test_gha_job_tracker_yaml.py \
    tests/test_gha_tracker_findings_dedupe.py -q
61 passed in 2.56s
```

The three tests that failed on the stale branch (`test_action_pin_baseline.py`,
`test_cost_readers_fail_loud.py`, `test_gha_job_tracker_cache.py`) pass on the
resolved tree (43 passed) — those failures came from the 2196-commit gap to
`main`, not from this change.

`tests/test_gha_tracker_peer_merge.py::test_peer_log_paths_are_not_imported`
still passes: a peer `log_path` is never imported.

## Known residual gap (not fixed here)

`main`'s extractor still matches zip members on the **raw** job name, so a job
named `trust-tuner / scan` (archive dir `trust-tuner _ scan`) matches neither
the directory pass nor the top-level `<n>_<flat name>.txt` pass, and its log is
skipped. The narrower fix for that lived in this PR's capture half and was
dropped to avoid regressing #1674; it needs its own PR against current `main`.
