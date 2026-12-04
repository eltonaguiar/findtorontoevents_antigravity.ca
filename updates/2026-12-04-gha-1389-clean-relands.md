# GHA #1389: clean re-lands of digest / index-creator / Rise of the Claw fixes

**Date:** 2026-12-04
**Source PRs:** #1424, #1429, #1430 (re-landed), #1434 (audit-dashboard part only)
**Issue:** #1389

## What was broken

- The three fix PRs were opened against a stale `main` and had become
  `CONFLICTING`. Their only real conflict was the
  `PARSED_ARTIFACT_COUNT` pin in `tests/test_reports_json_parseable.py`
  (386→387), which `origin/main` already carries (387), so re-applying it
  would be a no-op at best.
- #1434 mixed the intended silent-mask fix with 500+ files of other agents'
  hourly data churn (its own diff spans 508 files), so it could not be
  landed safely, and it also had drifted from `main`.

## What changed

Re-applied each PR's own diff (merge-base → head) on a fresh branch from
`origin/main`, excluding `tests/test_reports_json_parseable.py`:

- #1424: `tools/gha_raw_logs.py` + `gha-failure-digest.yml` publish live
  failures only (never quote a PASSED pytest line as the failure cause).
- #1429: `index-creator-content.yml` handles an empty body / non-200
  response instead of masking it.
- #1430: `deploy-riseoftheclaw.yml` push failure is surfaced as
  `::warning::` instead of a silent `|| true`.
- #1434 (salvaged): `audit-dashboard.yml` `active_picks_sync` and
  `audit_sync.py` failures now emit `::error::` and exit 1 (the job keeps
  `continue-on-error: true`, so the dashboard still runs).

The original `updates/` docs from each PR are carried over unchanged.

## How it was verified

- `python3 -m pytest tests/test_gha_raw_logs_filtering.py tests/test_gha_raw_logs_escape.py tests/test_index_creator_workflow_curl.py tests/test_deploy_riseoftheclaw_push_mask.py` → 31 passed.
- `python3 -m pytest tests/test_reports_json_parseable.py` → 7 passed
  (pin untouched, still 387).
