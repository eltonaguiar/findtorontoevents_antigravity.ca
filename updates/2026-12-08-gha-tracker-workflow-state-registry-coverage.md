# GHA tracker: workflow state + registry coverage

## What was broken

The tracker's inventory was built by globbing `.github/workflows/*.y*ml`, and
the only per-workflow fact it recorded from the API was `wf_id`/`state`. Two
consequences:

1. **`INSERT OR REPLACE` wiped the state on every pass.**
   `refresh_workflow_rows()` used `INSERT OR REPLACE INTO workflows (...)`, which
   deletes the row and inserts a new one. `state` and `wf_id` are *not* in that
   column list, so both were reset to NULL each pass and only re-populated if the
   API step ran afterwards. The `--remine-yaml-changed` path returns before the
   API step, so a re-mine pass left every workflow with `state = NULL`.
2. **A disabled scheduled workflow was indistinguishable from an active one.**
   `ai-tournament-pipeline.yml` (daily, last run 2026-06-04) and
   `battle_test.yml` (hourly, last run 2026-06-13) both declare crons and both
   are `disabled_manually` on GitHub. The file-only inventory reported them as
   scheduled and healthy; the real answer is that neither has fired in ~6 months.
3. **27 registered workflows had no row at all.** They exist on the default
   branch but not in this checkout, so `targets` (derived from the file scan)
   skipped them: no runs, no jobs, no crons. "Is every scheduled job tracked?"
   was unanswerable for them.

## What changed

`tools/gha_job_tracker.py`

- `refresh_workflow_rows()` now uses `INSERT ... ON CONFLICT(path) DO UPDATE`,
  updating only the disk-derived columns (name, crons, job_names, uses,
  coe_jobs, yaml_job_count, yaml_sha). `state`/`wf_id` survive a file refresh.
- New `upsert_registry_workflows(store, by_path)` writes a row for **every**
  workflow the API lists: registry-only rows carry `name`/`wf_id`/`state` and
  `yaml_sha = NULL`, so they are identifiable and their schedule is *not*
  invented (`crons` stays NULL rather than being faked to `[]`).
- Collection `targets` now come from `by_path` (the API registry), not from the
  file scan, so the 27 registry-only workflows get their runs, jobs and logs
  recorded. The per-target `UPDATE ... state` loop was removed: the upsert
  already sets it for every path, including under `--only`.
- `write_report()` gains:
  - counts of registry-only workflows (checked against the filesystem, not
    `yaml_sha`, because a workflow deleted locally can still carry a stale hash)
    and of local files unknown to GitHub (`state IS NULL`, never runs);
  - a **"Scheduled workflows that are disabled on GitHub"** table, sorted by
    last run, which is the section that makes a dormant cron visible.

## Verification

- `pytest tests/test_gha_job_tracker.py tests/test_gha_job_tracker_cache.py
  tests/test_gha_job_tracker_yaml.py -q -p no:debugging` → **39 passed** (3 new:
  state survives a refresh; a registry-only workflow is recorded without a
  fabricated cron; a disabled scheduled workflow appears in the report with its
  cron and last run).
- Live pass through the cron wrapper: `434 workflows visible via API`, exit 0,
  **666 API calls** (41s), 437 rows = 434 registered + 3 local-only.
- Live DB after the pass: 2713 runs / 3084 jobs / 460 findings; state split
  `active 421`, `disabled_manually 13`, `unknown 3`; 19 rows have no local file.
- `SUMMARY.md` now renders the dormant table with both entries:
  `ai-tournament-pipeline.yml` (`33 12 * * *`, 2026-06-04T13:12:44Z) and
  `battle_test.yml` (`44 * * * *`, 2026-06-13T01:39:52Z).

## Not fixed here

- The 3 local-only workflow files (`weekly-stock-simulation.yml`,
  `daily-stock-refresh.yml`, `track-quick-picks.yml` / `gha-job-census.yml` —
  whichever are absent from the default branch) are recorded with `state = NULL`
  and still cost one wasted API call each per pass.
- Schedules of registry-only workflows are unknown by construction; reading them
  needs a contents API call per file, which is not worth ~19 calls per pass until
  one of them is suspected broken.
