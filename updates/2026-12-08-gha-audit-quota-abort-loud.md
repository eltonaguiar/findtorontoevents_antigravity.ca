# gha-workflow-audit: an exhausted quota aborts loudly instead of publishing 425 failures

**Date:** 2026-12-08
**Tool:** `scripts/gha_workflow_audit.py`
**Tests:** `tests/test_gha_workflow_audit_quota_abort.py` (4), plus
`tests/test_gha_workflow_audit_jobs_tri_state.py` and
`tests/test_gha_workflow_audit_never_run.py` — 34 audit tests total.

## What was broken

`Budget` already stopped the audit at the rate-limit floor (`remaining < 150`) and
`fetch_runs` / `fetch_jobs` re-raised instead of returning `None`, so API trouble
could not be turned into ~425 `RUN_QUERY_FAILED` findings. What was missing was the
message: `main()` let the `RuntimeError` escape, so an exhausted quota surfaced as
an unhandled Python traceback (exit 1) with no statement of what had happened or
that no census existed. A reader of the run log — or a step summary that only
checks for a report file — could mistake "we never read the API" for "the estate
came back clean".

## What changed

`main()` now wraps `audit()` and, on `RuntimeError`:

- prints `::error::audit aborted before publishing a census: <reason>`
- prints `::error::No counts were produced. This is NOT a zero-failure census: the
  API was not read. Re-run once the GitHub API quota resets.`
- writes the same statement to `$GITHUB_STEP_SUMMARY` when it is set
- returns **3** — distinct from 0 (census produced) and 2 (bad invocation)
- writes nothing to `--out`, so a later step cannot quote a partial artifact

## How it was verified

- `pytest tests/test_gha_workflow_audit_quota_abort.py -q` — 4 passed. The transport
  test drives a real `403` + `x-ratelimit-remaining: 0` through `audit()`, asserts
  the abort happens on the **first** runs query (not after all of them) and that no
  `gha_audit.json` is written; the CLI test asserts exit code 3, both `::error::`
  lines, the job-summary text, and that a completed census still prints its counts.
- Full audit suite: 34 passed (`-p no:playwright` is required because the repo-wide
  `--browser` option is defined twice in this checkout).
- Live quota-exhausted CLI run and a live stubbed-500 jobs run are recorded in
  `docs/review_2026-12-08/gha_census_tristate_run.json`.

## Why not "raise the retry count"

Waiting longer hides an API problem behind a longer wall-clock run and still
publishes nothing measurable. The abort states the measurement failure; the census
is re-run when quota is available.
