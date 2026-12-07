# GHA Failure Digest now reports skipped latest runs

**Date:** 2026-12-07
**Scope:** `.github/workflows/gha-failure-digest.yml`, `tools/gha_raw_logs.py`,
`tests/test_gha_raw_logs_filtering.py`

## What was broken

The digest reports the **latest completed run per workflow** whose conclusion is
`failure`, `timed_out` (or `cancelled` with `--include-cancelled`). A run whose
conclusion is `skipped` was in neither set, and a skipped run reports **green in
the Actions UI** — every job ended `skipped`, the run exits 0.

That is exactly how the AsterDEX cron was invisible for ~10 hours on 2026-12-06:
crons `12 * * * *` and `39 0 * * *` fired on schedule, every run concluded
`skipped` because an `if:` guard could never be true after #1521, and the digest
had no section in which that could appear. The failure was found by hand, not by
the reporter.

The same class covers any workflow whose gate depends on a `vars.*` nobody sets,
an `if:` that compares against an impossible value, or a schedule that only runs
under `workflow_dispatch`.

## What changed

**`tools/gha_raw_logs.py`**

- New `--include-skipped` flag, threaded through `latest_failing(..., include_skipped=)`.
- Latest runs with `conclusion == "skipped"` are collected into a separate
  `latest_skipped` list. They are **never** placed in `latest_failing`, because a
  skipped run is not a failure and inflating the failure count would be a lie.
- The same non-actionable filters as reds apply (`exclusion_reason`), so a skipped
  `push` run on an abandoned branch does not reappear in this section.
- **No log fetch** is made for skipped runs — there is no failing job to read, and
  fetching logs for a green run would waste the digest's API budget.
- `render_md` renders a dedicated section,
  `## Latest-run skipped: N workflow(s) that ran and did no work`, explicitly stating
  they are not failures, with the run id and a link.
- The no-failure path no longer ends the report at "No live failures" when skipped
  runs exist.

**`.github/workflows/gha-failure-digest.yml`**

- Passes `--include-skipped`.
- Counts `SKIPPED` alongside `FAILING`; the digest issue now opens/updates when
  `FAILING > 0` **or** `SKIPPED > 0`, and only closes when both are zero. A
  permanently skipped schedule therefore has a durable address instead of being
  permanently silent.
- The issue body gains a footnote separating skipped entries from failures, and the
  closing comment now names skipped runs as a reopen reason.
- The skipped section is *not* inside the `excluded-reds` markers, so the workflow's
  `awk` strip leaves it in the issue.

## How it was verified

Unit tests (`tests/test_gha_raw_logs_filtering.py`, 4 new cases, no network — `sh`,
the state map and `summarise_run` are stubbed):

- a skipped run lands in `latest_skipped`, not `latest_failing`, and costs no fetch;
- skipped support is off by default (`latest_skipped == []`);
- `render_md` says "ran and did no work" and "**not failures**", and does not render
  the workflow as a failure `##` entry;
- a skipped `push` on a feature branch is excluded like any other non-live run.

```
$ python3 -m pytest tests/test_gha_raw_logs_filtering.py \
    tests/test_panel_filename_guard.py tests/test_reports_json_parseable.py -q
30 passed, 2 warnings
```

Workflow syntax — YAML parses and the issue-posting shell step passes `bash -n`
(a nested double quote inside that `echo` was caught this way and removed).

Not verified: a live digest run with a genuinely skipped workflow in its window.
The next `:37 */2` scheduled run exercises it; the step summary and the
`gha-failure-digest` artifact show the section even if the issue post degrades.
