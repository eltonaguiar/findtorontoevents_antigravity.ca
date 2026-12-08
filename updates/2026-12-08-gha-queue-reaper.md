# GHA stale-queue reaper — the remedy that must exist before any `cancel-in-progress: false` flip

2026-12-08. Card `t_2072baf6`. Scope: add the reaper. The 48-writer flip is a
separate follow-up and is **not** done here (see "Not done", below).

## The hazard being closed

GitHub never expires a queued workflow run. In a `cancel-in-progress: false`
concurrency group, one run that enters the group and never starts blocks every
later run in that group for as long as it exists — indefinitely. This repo has
paid for that once, and `deploy-riseoftheclaw.yml` L36-46 records it:

- run `36580338652` created `2026-09-29T14:07:55Z`, still `queued` until it was
  explicitly cancelled at `2026-10-04T04:55:26Z`;
- of the 200 runs in that window, 193 were cancelled and 5 succeeded (all before
  the zombie appeared); the dashboard silently stopped deploying.

Until this change the repo had **no** automatic remedy: `tools/gha_queue_audit.py`
measured queued durations and wrote a report; it never cancelled anything, and
`.github/workflows/gha-queue-audit.yml` declared `actions: read`, so it could
not have cancelled even if asked.

## What was added

`tools/gha_queue_audit.py`:

| flag | behaviour |
| --- | --- |
| `--cancel-stale-queued` | scan the queue and force-cancel runs older than the threshold |
| `--max-queued-min N` | base threshold, default 30 (env `GHA_REAPER_MAX_QUEUED_MIN`) |
| `--dry-run` | report `would_cancel`, issue **no** writes |
| `--max-cancels N` | hard cap per run, default 20 (safety valve) |
| `--self-run-id` | never reaps this run (workflow passes `${{ github.run_id }}`) |
| `--only-workflow PATH` | restrict reaping to one workflow file (targeted remediation) |
| `--queue-timeout-margin-min N` | margin added to a workflow's own job timeout, default 15 |
| `--verify-write-permission` | non-destructive `actions: write` probe (see below) |
| `--no-timeout-floor` | diagnostics only: ignore the per-workflow timeout floor |

Behavioural detail that matters:

- **The queue is read by status, not by recency.** `GET /actions/runs` with no
  filter returns newest-first, so a run queued for days drops out of any fixed
  page window on a busy repo. The reaper calls `?status=queued`, `?status=waiting`
  and `?status=pending`; that filter is not time-bounded, which is the only way a
  5-day-old zombie is visible at all. `load_queued_runs()` is the function, and
  `test_queue_scan_is_status_filtered_not_recency_bounded` pins it.
- **Pagination does not stop on a short page.** During a 109-run queue burst
  GitHub answered page 2 with a single item while the old entries sat on page 3.
  Stopping at the first short page (the usual REST idiom) hid three of the four
  stale runs — the exact failure the reaper exists to prevent. The loader pages
  until `total_count` is reached (bounded by `--max-pages` defaults) and reports
  `api_reported_total` / `queue_listing_truncated` when GitHub still returns
  fewer runs than it counts, with a `::warning::` in the log.
- **Force-cancel, not cancel.** A queued run has no runner to receive the polite
  cancel. The reaper POSTs `/repos/{owner}/{repo}/actions/runs/{id}/force-cancel`
  and treats **HTTP 202 Accepted as success** (force-cancel answers 202; plain
  cancel answers 204). Missing 202 from the success set was a real bug in the
  first implementation — the deliberate-starvation experiment below caught it.
- **Re-check immediately before cancelling.** Between the scan and the cancel a
  run can start; force-cancelling it then would kill a running job. Each
  candidate is re-read and skipped (`started_since_scan`) if it is no longer
  queued/waiting/pending.
- **Per-workflow timeout floor.** A queued run can be legitimately waiting behind
  a long job. `discord-bot.yml` runs 355 minutes with `cancel-in-progress: false`
  *by design* (its own comment says so), so a newer trigger sitting `pending` for
  hours is not starvation. The reaper derives a floor from the workflow file's
  `timeout-minutes:` (largest value + margin; GitHub's 360-minute default when
  unreadable) and never fires before the blocking run could have ended. This is
  why the live dry-run below excludes the Discord Bot pending run at 279 minutes
  but keeps the ~10-hour writers.
- **Nothing is cancelled blind.** A run without a parseable `created_at` is
  skipped, and every cancellation is written to the report.

## Two variants of a stale queue entry (measured, not assumed)

The API's `status` field alone does not say whether a stale entry is starving a
group:

| observed | meaning | cancel/force-cancel | blocks its group? |
| --- | --- | --- | --- |
| `pending` + zero jobs | waiting behind its concurrency group | **202 Accepted**, run ends | yes — this is the starvation the reaper ends |
| `queued` + zero jobs | GitHub's *orphaned-run* variant: the record never entered the scheduler queue | **409** "Cannot cancel a workflow run that has not been queued yet" (both endpoints; `DELETE` is 403 while queued) | no — proven by newer runs of the same workflow completing afterwards |
| `queued` + jobs | queued for a runner | not observed on this repo today | n/a |

The reaper therefore records both, differently:

- real cancellations -> `cancelled`;
- orphaned variants -> `orphaned`, with `jobs: 0`, the 409 status, and
  `newer_run_completed_after` / `non_blocking` computed from the run history —
  and **not** counted as failures, so the reaper does not cry wolf every cycle.

## The report is auditable

`reports/gha_queue_audit.json` now carries:

```json
"reaper": { "enabled": true, "dry_run": false, "max_queued_minutes": 30,
            "timeout_margin_minutes": 15, "max_cancels": 20,
            "statuses": ["queued","waiting","pending"], "self_run_id": "...",
            "excluded_workflows": [".github/workflows/gha-queue-audit.yml"],
            "only_workflows": [],
            "queued_scanned": 5, "stale_found": 4, "cancelled_count": 0,
            "orphaned_count": 4, "failed_count": 0, ... },
"cancelled": [ { "run_id": ..., "workflow": ..., "workflow_path": ...,
                 "status_before": "pending", "created_at": ...,
                 "queued_age_minutes": 0.2, "effective_threshold_minutes": 0.0,
                 "mode": "force-cancel", "http_status": 202, "ok": true,
                 "reaped_at": ... } ],
"orphaned":  [ ... same shape + "jobs": 0, "orphan_reason": ...,
                "newer_run_completed_after": ..., "non_blocking": true ... ],
"would_cancel": [ ... dry-run only ... ],
"cancel_failures": [ ... 403/unknown detail ... ]
```

A reaper with no record is indistinguishable from a queue that never starved, so
every force-cancel lands in `cancelled` with run id, workflow and queued age.

## The workflow

`.github/workflows/gha-queue-audit.yml`:

- `permissions: contents: write, actions: write` (was `actions: read`; with read,
  every force-cancel returns 403 and the reaper is a silent no-op).
- Step 1 is `--verify-write-permission`: it POSTs force-cancel at an
  **already-completed** run. A terminal run cannot be cancelled, so GitHub answers
  `409 Cannot cancel a workflow run that is completed` — proof the write scope was
  accepted, with nothing to cancel. A token without `actions: write` gets `403
  Resource not accessible by integration` and the step fails hard.
- Step 2 previews the stale queue with `--dry-run` (no writes).
- Step 3 reaps for real with `--max-cancels 20` and `--self-run-id`.
- Dedicated concurrency group `gha-queue-reaper`, not shared with any writer, so
  the reaper cannot itself be parked behind the queue it is clearing.
  `cancel-in-progress: true` is deliberate: a superseded reaper run is useless
  (the newer run re-scans everything), and `true` means GitHub itself clears a
  stale queued reaper instead of leaving a zombie in this group. If the group is
  starved anyway that is tolerable — the run is 2-4 minutes (timeout 20) and the
  next 4-hourly cycle ends it; a starved writer group blocks commits.
- The reaper's own workflow path is excluded from reaping, and the live reap
  additionally excludes `ci.yml`, `verification-tests.yml` and
  `sports-smoke-and-e2e.yml`. **A queued test run that never ran is not a passing
  test run**: force-cancelling it turns "no signal" into a cancelled check that
  looks done, which is the blind CI this repo is trying to escape. The reaper
  therefore targets *writer* workflows, where a stale queue entry blocks
  commits; test/verification workflows are left to the failure guardian and to
  their own concurrency settings.

## Verification 1 — the 5-day run would have been caught (from its live payload)

1. The live API payload was fetched and committed as
   `tests/fixtures/gha_run_36580338652.json`:
   `id=36580338652`, `created_at=2026-09-29T14:07:55Z`,
   `updated_at=2026-10-04T04:55:26Z`, `status=completed`,
   `conclusion=cancelled`, `path=.github/workflows/deploy-riseoftheclaw.yml`.
   The 4 d 14 h 47 m 31 s lifetime is the full starved interval; GitHub did not
   expire it (`conclusion` is `cancelled`, not `stale`) — only an explicit cancel
   ended it.
2. `GET /repos/.../actions/runs/36580338652/jobs` shows the single `deploy` job
   with `created_at == started_at == 2026-09-29T14:07:56Z` and
   `completed_at=2026-10-04T04:55:25Z`, `conclusion=cancelled`. Note the API quirk
   that makes naive age code wrong: `run_started_at` is stamped at creation even
   for a run that never got a runner, so the reaper computes queued age from
   `created_at` — exactly what the card specifies.
3. `test_reaper_would_have_caught_run_36580338652_five_days_queued` feeds that
   real payload (as `status=queued`, the state it was in for those 4.6 days) to
   `select_stale_queued(now = created_at + 5 days, max_queued_min=30)` and asserts:
   selected, `queued_age_minutes == 7200.0`, workflow name
   `Deploy Rise of the Claw Dashboard`. `test_recorded_run_proves_github_did_not_expire_it`
   pins the lifespan/`cancelled` conclusion.
4. The status filter is load-bearing: a recency scan of the newest 400 runs (the
   audit's existing window) no longer contains a 5-day-old run on this repo.

## Verification 2 — a deliberate starvation, ended by the reaper (live run ids)

Harness: `.github/workflows/queue-reaper-selftest.yml` (merged in #1585,
`workflow_dispatch` only, no schedule, no real work) with
`concurrency: {group: queue-reaper-selftest, cancel-in-progress: false}` and a
`hold_seconds` input.

1. Dispatch A `47993339051` (`hold_seconds=420`) at `05:19:20Z`; it went
   `in_progress` at `05:19:42Z`.
2. Dispatch B `47993367631` at `05:19:33Z`; it sat `pending` — blocked in the
   same group, zero jobs. This is the reproduction of 36580338652's shape.
3. First reap attempt `05:20:29Z`: `POST .../runs/47993367631/force-cancel`
   returned **202 Accepted** and GitHub moved B to `completed/cancelled` at
   `05:20:38Z` **while A kept running**. That attempt exposed our own bug: the
   code only accepted 200/204, so it logged the 202 as a failure. Fixed, and
   `test_live_reap_force_cancels_and_records_run_workflow_queued_age` now asserts
   `http_status == 202`.
4. Dispatch C `47993546618` at `05:20:53Z` (`pending`, same group). Reaper at
   `05:21:03Z` with `--max-queued-min 0 --no-timeout-floor --only-workflow
   .github/workflows/queue-reaper-selftest.yml`:

   ```
   [REAP] queued=40 stale>0m=1 cancelled=1 orphaned=0 failed=0 started_since_scan=0
     - run 47993546618 Queue reaper self-test (...) queued 0.2m (pending, created 2026-12-08T05:20:53Z)
   ```

   POST force-cancel -> `202`; the record landed in `cancelled` with run id,
   workflow and queued age. C became `completed/cancelled` at `05:21:14Z`; A
   `47993339051` stayed `in_progress`. The reaper ended the starvation without
   touching the run holding the group.

   The full report of that run is committed as
   `reports/gha_queue_reaper_selftest.json` (its `cancelled[0]` carries run id
   47993546618, workflow, `queued_age_minutes: 0.2`, `http_status: 202`,
   `ok: true`).

   The same harness also proves the threshold path: at `--max-queued-min 30` B/C
   (age < 1 min) are not selected; at `0` they are.

## Verification 3 — the orphan variant, measured on the live queue

At `05:1xZ` four runs had been `queued` for 590-600 minutes with zero jobs
(`47899532422` CI, `47899532172` Verification Tests, `47899650191` Swarm State
Sync, `47900249436` Multi-Asset Copytrader Scanner). `cancel` and `force-cancel`
both returned `409 Cannot cancel a workflow run that has not been queued yet`;
`DELETE /actions/runs/{id}` returned `403 Could not delete the workflow run`.

They are not starving anything: each workflow completed newer runs while they sat
there (Swarm `47992604615` 05:13:44Z, Verification `47992279169` 05:11:16Z,
Multi-Asset `47989125852` 04:46:34Z, CI `47992824168` 05:15:20Z). The reaper
therefore records them under `orphaned` with `jobs: 0`, `http_status: 409`,
`newer_run_completed_after` and `non_blocking: true`, instead of four failures
every cycle.

The orphans also exposed the pagination hazard above: in one cycle with 109 runs
queued, GitHub's list endpoint returned a 1-item second page and only 101 of 109
runs, hiding all four. After fixing the loader to page until `total_count`, a
later cycle recovered three of the four (612/611/602 minutes) and the fourth
appeared in other cycles — GitHub's listing of orphaned records is itself
eventually consistent. `queue_listing_truncated` makes that visible instead of
silently reporting an empty queue.

## Verification 4 — production run on `main`

PR #1583 merged the reaper; `workflow_dispatch` run `47992688128` completed
`success` with every step green, including
`Verify actions: write permission (non-destructive probe)` and
`Reap stale queued runs`. Its committed report is what exposed the 202/409
handling above (four `cancel_failures`), which this follow-up fixes; the next
scheduled/dispatched run rewrites `reports/gha_queue_audit.json` with
`cancelled`/`orphaned` and `failed_count: 0`.

## Tests

`tests/test_gha_queue_audit_reaper.py` — 19 tests, all green:

- the recorded 5-day zombie is selected at 7200 minutes from the real payload;
- the real payload proves no GitHub expiry (4.6-day life, `cancelled`);
- status-filtered queue scan (not recency) is asserted on the request params;
- fresh runs, missing `created_at`, own run/workflow exclusion, `--only-workflow`;
- long serialized workflow is not reaped before its own timeout;
- dry-run posts nothing and fills `would_cancel`;
- live reap force-cancels (202) and records run/workflow/queued age;
- started-since-scan skip, `--max-cancels` cap, 403 surfaced as failure;
- orphaned queued run recorded (not a failure) with zero jobs, and marked
  `non_blocking` when a newer run of the same workflow completed;
- permission probe: 409 = authorized (exit 0), 403 = missing scope (exit 1).

## Not done (deliberately)

- No `cancel-in-progress: true -> false` flip. That is the follow-up card, gated
  on this reaper being green on `main`.
- PRs #1571 and #1568 are untouched (both open; #1568 flips 52 writers).
- `guard-bare-git-add.yml`, `secret-scan.yml`, `sports-smoke-and-e2e.yml` are not
  touched (`contents: read`; their "write" matches are a step name, a history
  scan and a markdown hint).
- `deploy-riseoftheclaw.yml` is not flipped (shared `github-pages` group; reason
  already in the file).

## Follow-up 2026-12-08 — the report no longer contradicts the reaper

Run `47995160750` printed both numbers for the same queue:

```
Queued stuck >30m: 0
[REAP]    queued=5 stale>30m=2  cancelled=0 orphaned=2 failed=0
```

The audit counted `queued_stuck` from the 400-run recency scan while the reaper
counted by status. The two 11-hour-old zero-job phantoms were outside the window,
so the committed report advertised a clean queue. PR #1609 (merge `9bd40677`)
makes `queued_stuck` the reaper's own selection — the status-scoped listing
unioned with the recency scan, same threshold, timeout floor, exclusions and
self-run-id — and adds `queued_stuck_summary` plus `queue_scan` to the report. A
failed status listing now exits 1 and is marked incomplete instead of
publishing zero.

Production run `47998242025` (`workflow_dispatch`, `main`):

```
Scanned 404 runs (400 by recency + 5 by status)
Queued stuck >30m: 2
[REAP] queued=5 stale>30m=2 cancelled=0 orphaned=2 failed=0 started_since_scan=0
Queued stuck split: 2 total = 2 orphaned (zero-job phantoms, non-cancellable) + 0 cancellable [cancelled=0 failed=0 unresolved=0]
```

The dry-run step in the same run printed `Queued stuck >30m: 4` and
`[DRY-RUN] stale>30m=4` (dry-run keeps test workflows in scope), so the equality
holds on both paths. The committed `reports/gha_queue_audit.json` (commit
`8ff5c6149`) now carries `queued_stuck_summary` with `total: 2`, `orphaned: 2`,
`orphaned_run_ids: [47899650191, 47900249436]`, `cancellable: 0`,
`split_known: true`, `incomplete: false`, and `queue_scan.status_loader_ok: true`.

Exclusions and the 409 -> `orphaned` + `non_blocking` handling are unchanged:
`excluded_workflows` still lists `ci.yml`, `verification-tests.yml` and
`sports-smoke-and-e2e.yml`, and both orphans still record `http_status: 409`,
`jobs: 0`, `non_blocking: true`.

Tests: `tests/test_gha_queue_audit_reaper.py` — 24 passed. Four new tests use
`tests/fixtures/gha_queued_orphan_11h.json`; all four fail against the previous
tool and pass on the fix.
