# Registry audit: `NEVER_RUN` was a claim, not a measurement

Date: 2026-12-08
Script: `scripts/gha_workflow_audit.py` (workflow `gha-workflow-audit.yml`, daily 06:17 UTC, report-only)

## What was broken

The 2026-12-07 census (`#7`, artifact run `47765243096`) reported:

```
workflows=425  HIGH=16  MED=3  LOW=51  OK=355  api_calls=631  logs_scanned=82
```

All three MED rows were `NEVER_RUN`, and all three were wrong:

| workflow | before | measured |
|---|---|---|
| Audit Hourly Update | `NEVER_RUN`, runs considered 0 | 4,277 runs total, 2,500 on `main`, latest `47994031968` at 05:24:36Z |
| GHA Skipped-Run Gate | `NEVER_RUN`, runs considered 0 | 11 runs on `main`, latest `47986703707` at 04:27:32Z |
| Quant Auditor (fast PR check) | `NEVER_RUN`, triggers `[]` | 0 runs on `main` (331 PR-branch runs); belongs to `PR_ONLY_NEVER_RUN` |

Two independent writer bugs produced one wrong claim:

1. **No unverified state.** `fetch_runs()` returned `[]` for any non-200 or empty
   body, and the classifier dispatched `if not runs:` to `NEVER_RUN`. A failed
   query and a measured zero were the same value, so a transient API result
   became a permanent never-ran claim.
2. **Quoted `on` key.** `.github/workflows/quant-auditor-fast-pr.yml` line 13 is
   `'on':`. The trigger parser only matched `^on:`, so `triggers` was `[]` and
   the `PR_ONLY_NEVER_RUN` branch could never fire.

## What changed

`scripts/gha_workflow_audit.py`:

* `fetch_runs()` now returns `None` when the query did not succeed (non-200,
  empty body, missing `workflow_runs` key, or a transient `RuntimeError`) and
  `[]` only when a 200 response actually returned zero runs. Rate-limit
  exhaustion still aborts the census instead of marking rows unverified.
* `RUN_QUERY_FAILED` is a new MED state, counted separately in
  `run_query_failed_count`, `run_query_failed[]` and `never_run_tier`. A row is
  only `NEVER_RUN` when a successful query measured zero.
* `parse_definition()` accepts `on:`, `'on':` and `"on":` (top-level and inline
  forms) and quoted nested trigger keys.
* The report states which tier was re-derived (`never_run_tier.re_derived`) and
  whether the run queries were `verified` or `partial`.
* The anchored log scan (`^::error`, `^##[error]`, `Process completed with exit
  code N.`), the log sample, the API-call budget, the report-only design and the
  artifact upload are unchanged.

The never-ran class was not deleted: a 200 with an empty run list still emits
`NEVER_RUN`, and a regression test pins that.

## Before / after (re-derived tier)

| | before (run 47765243096) | after (run 47998928942, main `3c0752ed`) |
|---|---|---|
| workflows inspected | 425 | **427** |
| HIGH | 16 | 16 |
| MED | 3 (all three `NEVER_RUN`) | **1** (`HEAD_UNCOVERED`) |
| LOW | 51 | 57 |
| OK | 355 | 353 |
| `RUN_QUERY_FAILED` | n/a (no such state) | 0 |
| never-ran tier | `NEVER_RUN`=3 | `NEVER_RUN`=0, `PR_ONLY_NEVER_RUN`=4, `MANUAL_NEVER_RUN`=1, `NO_RUNS_REUSABLE`=2, `RUN_QUERY_FAILED`=0 (query state `verified`) |
| API calls / logs scanned | 631 / 82 | 633 / 80 |

The production run was dispatched on the fix commit after it landed on `main`.
A pre-push re-run at `1b1d5065` measured the same 427 workflows as OK=354/LOW=56;
the difference is main advancing between the two, not a classification change.

After rows for the three workflows:

* **Audit Hourly Update** — `OK`, run `47994031968` (`success`, 05:24:36Z).
* **GHA Skipped-Run Gate** — `OK`, run `47986703707` (`success`, 04:27:32Z).
* **Quant Auditor (fast PR check)** — `LOW` / `PR_ONLY_NEVER_RUN`, triggers parsed as `['pull_request']`, 0 runs on `main`.

Machine-readable evidence: `docs/review_2026-12-08/registry_audit_never_run_fix.json`.

## Verification

* `python -m pytest tests/test_gha_workflow_audit_never_run.py -q` — **15 passed**.
  Covers: 404 → `None`; empty body → `None`; missing key → `None`; 200 with
  `workflow_runs: []` → `[]`; stubbed 404 → `RUN_QUERY_FAILED` (MED) and never
  `NEVER_RUN`; measured zero still `NEVER_RUN`; PR-only measured zero →
  `PR_ONLY_NEVER_RUN`; quoted `on` in all three forms; line-anchored log scan
  ignores the word "error" in echoed script text.
* End-to-end 404 against the live API: a workflow record pointed at id
  `999999999` produced `findings=["RUN_QUERY_FAILED"]`, `severity=MED`,
  `never_run_tier.query_state="partial"`, `never_run=0`.
* HIGH findings still cite a run id and the exact log line (e.g. Audit Drift
  Telemetry run `47957595062`: `0_drift.txt: ##[error]Process completed with
  exit code 1.`).
* Full re-run against `origin/main` with the workflow's own arguments
  (`--log-sample 10 --job-sample 60`) completed with 427 workflow objects.
* Production run `47998928942` (`workflow_dispatch`, head `3c0752ed73f`,
  `conclusion: success`) published the artifact this table's "after" column is
  taken from: never-ran tier `never_run=0`, `pr_only_never_run=4`,
  `run_query_failed=0`, query state `verified`.
