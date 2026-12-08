# Jobs-query third state + retired MASKED_STEP_FAILURE detector

Date: 2026-12-08
Card: `t_77c7f9fd` (follow-up to `t_16a8aaec`, which added the runs-query third state)

## What was broken

Two leftovers in `scripts/gha_workflow_audit.py`, both of the same shape: a writer
that skipped a state.

1. **`fetch_jobs` collapsed a failed query to `[]`.** Its caller then computed
   `skipped = [...]` and `masked = [...]` from `jobs == []`, so a failed jobs query
   added **no finding at all** — it read as "every job fine". The identical defect
   had just been fixed one function over in `fetch_runs` (a failed run query made
   `Audit Hourly Update`, which has 2,500 runs on main, report `NEVER_RUN`).

2. **`MASKED_STEP_FAILURE` could not fire for the class it names.** It required
   `step.conclusion in ("failure", "timed_out")` while the job concluded `success`.
   For a `run:` block whose last command succeeded but an earlier command failed,
   GitHub reports the step as `success` with `outcome: None` and the job as
   `success` — there is no API field for the failure. Production proof:
   `db-freshness-guardian` run `47764851843`, step 5 "Run DB freshness check",
   `conclusion: success`, `outcome: None`, log ends
   `##[error]Process completed with exit code 1.` Empirically it fired on **0 of
   425** workflows while `SILENT_ERROR` (the text scan for the same phenomenon)
   fired **7** times. A field that looks like coverage but provides none is worse
   than an absent field: a reader sees "0 masked step failures" and concludes there
   are none.

A third defect surfaced while validating the 7 text-scan hits: one of them was
`gha-failure-digest` quoting a marker it had found in another workflow's log
(`0_digest.txt: ##[error]Process completed with exit code 1.` — trailing backtick).
A monitor reporting a failure is not a masked failure.

## What changed

- `fetch_jobs()` now returns `Optional[List]`:
  - `None` = unverified query (non-200, non-dict body, missing `jobs` key, or a
    `RuntimeError` that is not budget exhaustion)
  - `[]` = a successful query that measured zero jobs
  - budget exhaustion still re-raises (same contract as `fetch_runs`)
- The caller records **`JOBS_QUERY_FAILED`** (MED) plus `jobs_query: "failed"` and
  the run id, and continues the census. The count is published as
  `jobs_query_failed_count` in the JSON, the markdown report and the CLI summary,
  next to `run_query_failed_count`.
- `MASKED_STEP_FAILURE` and `masked_steps` are **deleted**, including the dead
  entry in `HIGH_SEVERITY` and in the log-target trigger set. A comment at the
  regex block records why, so it is not reintroduced.
- `SILENT_ERROR` keeps its line-anchored scan and gains a content guard:
  a marker is ignored when the line ends in a backtick (a reporter wrapped it for
  markdown) or carries a grep-style `path:line:` prefix (a citation of another
  file's log). Ignored samples are kept under `log_hits.quoted_marker_ignored` and
  summarised in `silent_error_guard`, so the exclusion is auditable rather than
  silent. The guard is narrow: `##[error]sh: `npm`: command not found` (a backtick
  inside a real message) still counts.

## How it was verified

- 14 new tests in `tests/test_gha_workflow_audit_jobs_tri_state.py`; together with
  the existing 16 in `tests/test_gha_workflow_audit_never_run.py`, **30 pass**.
  They cover, with no network access:
  - stubbed non-200 / empty body / non-dict body / missing `jobs` key → `None`
  - transient error → `None`; budget exhaustion → re-raise
  - `200 {"jobs": []}` → `[]`
  - end-to-end: a stubbed failed jobs query produces MED `JOBS_QUERY_FAILED`
    on the row and a published `jobs_query_failed_count`, with no `masked_steps`
    key and no `MASKED_STEP_FAILURE` finding
  - a measured zero jobs query stays clean
  - the quoted marker (trailing backtick) and the `path:line:` annotation are
    ignored; a real marker is kept; a backtick inside a real message still counts
  - a green run whose only hit is a quoted marker does **not** get `SILENT_ERROR`
- Full census re-run against `main`: see
  `docs/review_2026-12-08/fetch_jobs_tri_state_and_masked_detector_retired.json`
  for the before/after distribution and the per-row evidence.

## Census, before and after (same args as `gha-workflow-audit.yml`)

| run | code | workflows | HIGH | MED | MASKED_STEP_FAILURE | `masked_steps` rows | SILENT_ERROR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| production `48002465518` (06:32Z) | pre-fix | 430 | 11 | 2 | 0 | 0 | 4 |
| local 06:42Z on `d71f98bd` | post-fix | 430 | 9 | 1 | deleted | key absent | 0 |
| production `48004676381` (06:49Z) | post-fix | 432 | 9 | 2 | deleted | key absent | 0 |

- **`masked_steps` is gone** from every row in both post-fix censuses (and from
  `HIGH_SEVERITY`); the key does not exist any more, so nobody can read it as
  "0 masked failures".
- **`JOBS_QUERY_FAILED` and `RUN_QUERY_FAILED` are both published** as
  `*_query_failed_count` in the JSON, the markdown header and the CLI summary.
  Both were 0 in the 432-workflow production run: every query verified.
- **The digest false positive is fixed in production terms.** In the pre-fix
  census `GHA Failure Digest` was HIGH `SILENT_ERROR` with two hits of
  `0_digest.txt: ##[error]The operation was canceled.` (trailing backtick). In the
  post-fix local census the same row is **OK** and the marker is recorded under
  `log_hits.quoted_marker_ignored`.
- **`SILENT_ERROR` is 0 in both post-fix censuses because the class was not
  sampleable at scan time, not because the detector weakened.** The census only
  log-scans green latest runs; at 06:42-06:50Z the six real workflows' latest runs
  were red or still in progress. Re-running the unchanged detector against the
  exact logs cited for the 7 hits gives **6/6 real** (audit-drift-telemetry,
  backfill, weekly-stock-simulation, worldclass-pipeline, db-freshness-guardian,
  copy-trader-intelligence) and **0 real + 1 ignored** for gha-failure-digest.

Evidence JSON: `docs/review_2026-12-08/fetch_jobs_tri_state_and_masked_detector_retired.json`.
