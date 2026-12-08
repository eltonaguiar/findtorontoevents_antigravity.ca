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
| `--queue-timeout-margin-min N` | margin added to a workflow's own job timeout, default 15 |
| `--verify-write-permission` | non-destructive `actions: write` probe (see below) |

Behavioural detail that matters:

- **The queue is read by status, not by recency.** `GET /actions/runs` with no
  filter returns newest-first, so a run queued for days drops out of any fixed
  page window on a busy repo. The reaper calls `?status=queued`, `?status=waiting`
  and `?status=pending`; that filter is not time-bounded, which is the only way a
  5-day-old zombie is visible at all. `load_queued_runs()` is the function, and
  `test_queue_scan_is_status_filtered_not_recency_bounded` pins it.
- **Force-cancel, not cancel.** A queued run has no runner to receive the polite
  cancel; the reaper POSTs `/repos/{owner}/{repo}/actions/runs/{id}/force-cancel`.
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
  but keeps the 10-hour writers.
- **Nothing is cancelled blind.** A run without a parseable `created_at` is
  skipped, and every cancellation is written to the report.

## The report is auditable

`reports/gha_queue_audit.json` now carries:

```json
"reaper": { "enabled": true, "dry_run": false, "max_queued_minutes": 30,
            "timeout_margin_minutes": 15, "max_cancels": 20,
            "statuses": ["queued","waiting","pending"], "self_run_id": "...",
            "excluded_workflows": [".github/workflows/gha-queue-audit.yml"],
            "queued_scanned": 5, "stale_found": 4, "cancelled_count": 4, ... },
"cancelled": [ { "run_id": ..., "workflow": ..., "workflow_path": ...,
                 "status_before": "queued", "created_at": ...,
                 "queued_age_minutes": 600.5, "effective_threshold_minutes": 30.0,
                 "mode": "force-cancel", "http_status": 204, "ok": true,
                 "reaped_at": ... } ],
"would_cancel": [ ... same shape, dry-run only ... ],
"cancel_failures": [ ... 403/409 detail ... ]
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
- The reaper's own workflow path is excluded from reaping.

## How the reaper-would-have-caught-run-36580338652 claim was verified (not asserted)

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
4. `test_live_reap_force_cancels_and_records_run_workflow_queued_age` asserts the
   exact request: `POST /repos/{owner}/{repo}/actions/runs/36580338652/force-cancel`,
   and that the report's `cancelled` entry carries run id, workflow and age.
5. The status filter is the load-bearing part: had the reaper scanned only the
   newest 400 runs (the audit's existing window), a 5-day-old queued run on this
   repo would already be off the page. `load_queued_runs` asks for status instead,
   which is time-unbounded.

A POST to force-cancel `36580338652` today answers `409 Cannot cancel a workflow
run that is completed.` — the same response the permission probe relies on.

## Live dry-run (real queue, 2026-12-08T05:1xZ, no writes)

```
[DRY-RUN] queued=5 stale>30m=4 cancelled=0 failed=0 started_since_scan=0
  - run 47899532422 CI                          600.5m (queued, created 2026-12-07T19:12:20Z)
  - run 47899532172 Verification Tests          600.5m (queued, created 2026-12-07T19:12:20Z)
  - run 47899650191 Swarm State Sync            599.4m (queued, created 2026-12-07T19:13:26Z)
  - run 47900249436 Multi-Asset Copytrader ...  590.5m (queued, created 2026-12-07T19:22:24Z)
  (excluded) 47954708149 Discord Bot Persistent 279.1m pending, floor 370m from its 355m timeout
```

Four runs have been queued for ~10 hours with 10-30 minute job timeouts: the
starvation is not hypothetical, it is the current state of the repo.

## Tests

`tests/test_gha_queue_audit_reaper.py` — 16 tests, all green:

- the recorded 5-day zombie is selected at 7200 minutes from the real payload;
- the real payload proves no GitHub expiry (4.6-day life, `cancelled`);
- status-filtered queue scan (not recency) is asserted on the request params;
- fresh runs, missing `created_at`, own run/workflow exclusion;
- long serialized workflow is not reaped before its own timeout;
- dry-run posts nothing and fills `would_cancel`;
- live reap force-cancels and records run/workflow/queued age;
- started-since-scan skip, `--max-cancels` cap, 403 surfaced as failure;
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
