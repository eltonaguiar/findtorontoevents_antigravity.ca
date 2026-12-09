# 2026-12-08 - the GHA tooling that watches every workflow was itself red

Three of the fleet's own detectors were failing or had never run, so the fleet was
auditing itself with blind spots. All three causes are now fixed on `main`; this
file records the failing step, the error line and the fix.

## 1. `gha-quality-framework` (cron `13 */6`) - run 48129000161, job `quality`

Failing step: **"Gate on NEW blocking violations (baseline)"**.

Error line (from the job log):

```
--check (baseline): 10 NEW blocking violation(s) of 89 total
  NEW Q5 (repo): 2 workflows write /issue_body.md
  NEW Q7 Full Suite Timing (non-blocking): gate-shaped step swallows failure: Time the full suite (measurement, not a gate)
  NEW Q7 Consistency Guards: gate-shaped step swallows failure: Measure the test tree (collect-only, nothing executed)
  NEW Q8 Automated Reporting: 1 job(s) without timeout-minutes
  ... (6 more Q8, one per caller of _schedule-fields.yml)
##[error]Process completed with exit code 1.
```

All 10 "new violations" were **rule gaps, not repo defects** - three false-positive
classes, every one of them a legitimate pattern:

| class | count | why it was wrong | fix |
|---|---|---|---|
| Q8 missing timeout | 7 | The 7 workflows call a reusable workflow (`uses: ./.github/workflows/_schedule-fields.yml`). GitHub **rejects** `timeout-minutes` on a reusable-call job; the timeout lives in `_schedule-fields.yml` (`timeout-minutes: 5`). | `inventory()` now records `reusable_jobs` and skips them in `job_timeouts`; Q8 only judges jobs that can carry a timeout. |
| Q5 duplicate producer | 1 | The two files are `${RUNNER_TEMP}/issue_body.md` - per-run scratch, one directory per job. `ARTIFACT_RE` matched the leading `/issue_body.md` and called it a shared repo artifact. | Absolute paths are skipped: scratch can never be a repo artifact. |
| Q7 silent gate | 2 | Both steps name themselves as measurements ("measurement, not a gate", "collect-only, nothing executed") and carry `continue-on-error: true` by design. `TOLERANT_DECL_RE` already honoured `non-blocking`/`(loud`, but not these. | `measurement`, `not a gate`, `collect-only` added to the tolerant-declaration vocabulary. |

`--self-test` now pins all three shapes as fixtures (`REUSABLE_CALL_WF`,
`TEMP_WRITE_WF`, `MEASUREMENT_WF`); a future edit that re-opens a gap fails the
self-test instead of reddening the scheduled gate six hours later.

Verification: `python tools/gha_quality_framework.py --check --baseline
GHACTIONS_LIVE/gha_quality_baseline.json` -> `0 NEW blocking violation(s) of 77
total`; `--self-test` -> `SELF-TEST PASS` (11 rule fixtures + 3 pins).

## 2. workflow-lint / actionlint - runs 48102295972, 48102292047, job `actionlint`

Error line:

```
.github/workflows/db-backup-email.yml:197:13: constant expression "false" in condition. remove the if: section [if-cond]
197 |         if: false
```

The "Send backup email" step was disabled on 2026-05-31 (INCIDENT_OVERALL #36:
50webs SMTP answers `550 relay not permitted`) by parking `if: false` on it. A
constant condition is an actionlint error, so a dead step kept `workflow-lint` red
on every `.github/workflows/**` push for six months.

Fix: the dead step is deleted (rationale preserved as a comment with the
re-enable recipe; the body is in git history). `actionlint -shellcheck=
.github/workflows/*.yml` is now silent.

## 3. `gha-summary-report` (cron `50 */6`) - run 48135287854, job `generate-and-publish`

Failing step: **"Commit summary artifacts"**.

```
=== Push attempt 1/8 (budget 1500s) ===
Rebase failed or timed out, trying merge strategy...
 ! [rejected]  main -> main (fetch first)
=== Push attempt 3/8 (budget 1500s) ===
##[error]Commit/push budget 1500s exhausted before backoff; aborting
```

The job committed `reports/gha_actions_summary.{json,html}` and then never landed
it. `safe_commit_push.sh` was running in rebase/merge mode, and main on this repo
takes a commit roughly every 14-20s: each attempt spent `GIT_PULL_TIMEOUT=180` on
a rebase *and* up to another 180s on the merge fallback, then pushed a base that
had already moved. 1500s = 3 attempts = 3 losses.

Fix: the script already ships an **index-only** mode (`SAFE_COMMIT_INDEX_ONLY=1`)
built exactly for this: it fetches the tip blobless, reads origin's tree into a
private index, overlays only the caller's files, and commits with the fetched tip
as parent - no merge base, no working-tree move, seconds per attempt. The workflow
sets `SAFE_COMMIT_INDEX_ONLY: "1"`; the step's own "Verify summary pushed to
origin/main" step still proves the artifact reached `origin/main`.

## 4. Wire-or-delete: `gha-job-census.yml` and `gha-scan-job.yml`

Neither had ever run. They are different animals:

- **`gha-job-census.yml` - WIRE (and repair: it could never have published).**
  It carries `schedule: 41 */6 * * *` plus `workflow_dispatch` and a real tool
  (`tools/gha_job_census.py`, 32 unit tests). It showed 0 runs because it only
  landed on `main` on 2026-12-08 20:53Z and the cron had not reached `:41` yet.
  The first dispatch proved it was **broken, not just unscheduled**: run
  `48160136216` was green through `Unit tests`, `Run the census` and `Summary`,
  then died in **"Commit the census and the ledger"** after **0 seconds**:

  ```
  safe_commit_push.sh : "ERROR: No commit message given. Usage: ..." -> exit 2
  ```

  Line 162 called `safe_commit_push.sh` **with no arguments**; that helper's first
  check is `if [ $# -eq 0 ]; then ... exit 2` - "it is not a push-only tool". The
  step had already done the `git add` + `git commit`, so it needed the push-only
  helper. Fixed to `SAFE_PUSH_BUDGET_SEC=480 bash .github/scripts/safe_push.sh`
  with `TOKEN_FOR_PUSH` in `env` (the pattern `gha-quality-framework.yml` already
  uses), then re-dispatched. A census nobody schedules is a blind gate; a census
  that is scheduled but cannot publish its ledger is the same blind gate with a
  green badge on it.
- **`gha-scan-job.yml` - KEEP, never delete.** It has **no triggers by design**:
  it is `on: workflow_call` only, a reusable job body with two live callers
  (`consensus-outcome-tracker.yml`, `adaptive-trust-tuner.yml`). Its runs are
  attributed to the caller, so "0 runs ever" is the expected reading, not a dead
  gate. Deleting it would break both callers.
