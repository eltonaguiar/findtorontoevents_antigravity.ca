# 2026-12-08 — Scheduled job census that flags workflows above a 50% failure rate

## What was missing

Two census tools already existed, and neither answers "how often does this
workflow fail?":

* `tools/gha_workflow_census.py` (`gha-workflow-census.yml`, 6-hourly) asks **"does
  every workflow have a current conclusion?"** — one `runs?per_page=1` call per
  workflow, so each workflow is only ever *red right now* or not;
* `actions-failure-guardian.yml` (30-minutely) retries failed runs.

The 2026-12-08 job census showed why the rate question matters: `hardening gates`
failed **31 of 38** verdicts (81.6%) in a 2.5-hour window, while every
latest-run view showed the same thing as every other red workflow — one red run.
A chronic flapper and a one-off breakage look identical there.

## What was added

**`tools/gha_job_census.py`** (stdlib only)

Records a **job-level ledger** for a run window and flags every workflow whose
failure rate exceeds a threshold.

* **Denominator rule 1 — `cancelled` is not a failure and not a pass.** Cancelled
  runs are removed from the denominator, never counted as successes. An
  11-second run with 3–6 skipped steps is the push-burst cancel cascade. Counting
  those as passes is how a broken workflow is laundered into a healthy-looking
  30% instead of its real 50%. A workflow with no non-cancelled verdicts has
  `failure_rate: null` and is never flagged.
* **Denominator rule 2 — a rate needs a floor.** `--min-runs` (default 5) prevents
  "1 failure out of 1 = 100%" from being flagged, and the report says so in
  `flag_reason` rather than staying silent.
* **"Stays above" is checked across reports.** `--previous` marks a workflow
  `persistent` when it was flagged in both reports, so a single bad afternoon is
  not reported as a chronic failure.
* **The ledger is a window.** `--jobs-json` is unioned with `--runs-json` instead
  of being subordinate to it. The 2026-12-08 ledger holds 291 runs while the
  matching runs payload holds 180; using the payload alone moved `hardening gates`
  from 31/39 to 24/32 and would have understated the rate by 4.5 points.
* **It reports what failed, not only how often.** Per workflow: job totals, jobs
  failed, and `failing_steps` sorted by frequency. For `hardening gates` that is
  `Render-time gate (fail closed)` ×20, then the registry-mirror and EQ-05 gates.
* Accepts three input shapes (`gha_qa.py`'s `{repos:[...]}`, a raw REST page, a
  flat list) and dedupes a run that appears in more than one.

**`.github/workflows/gha-job-census.yml`**

6-hourly (`41 */6 * * *`), plus `workflow_dispatch` with `limit`, `threshold`,
`min_runs` and `repos` inputs. Runs the unit tests, writes
`reports/gha_job_census.json` + `reports/gha_jobs_ledger.json`, prints the summary
into the step summary, and commits both with `[skip ci]` through
`safe_commit_push.sh`.

Cost: 1 listing + 1 jobs call per run, so ~61 calls per repo per run at the
default `--limit 60` — about 1% of the hourly `github.token` budget. The tool
refuses to start below `--min-quota` rather than starving other jobs.

Cross-repo: `github.token` cannot read another repository's Actions, so the
`repos` input is only honoured for a foreign repo when a `GH_PAT` secret exists;
otherwise that repo is skipped with a `::warning::` and the job still succeeds.

The flag is deliberately **non-blocking** (`--fail-on-flagged` exists but is not
used). This repo already carries standing fail-closed gates; a chronic-flapper
report that fails its own workflow every 6 hours would train everyone to ignore
it.

## Result on the real 2026-12-08 ledger

```
window: 291 runs / 75 workflows (2026-12-06T02:31:27Z -> 2026-12-08T05:51:07Z), 46 still in flight
flag: failure_rate > 50% and >= 5 verdicts (cancelled runs excluded from the rate)

FLAGGED WORKFLOWS (1; 0 also flagged in the previous report):
  hardening gates  [eltonaguiar/antigravity_review_Nov192026]
    31/39 verdicts failed = 79.5% (runs 40, cancelled 0, in flight 1)
    jobs failing: 31/38
    step: Render-time gate (fail closed) (20)
    step: EQ-05 re-scope gate (proxy claim withdrawn) (3)
    step: Forward registry mirror equals the source of record (fail closed) (3)
```

Exactly one workflow in the window clears the flag, and it is the one manual
analysis found.

## Verification

```
python3 tests/test_gha_job_census.py    # 27 tests, OK
```

The suite pins the real arithmetic (31/38 → flagged, 81.6%), the cancelled-run
exclusion (3 fail / 3 pass / 4 cancel is 50%, not 30%), the `min-runs` guard, the
all-cancelled `null` rate, the persistence rule, all three input shapes,
deduplication, the ledger union, and the CLI's exit codes including
`--fail-on-flagged`.
