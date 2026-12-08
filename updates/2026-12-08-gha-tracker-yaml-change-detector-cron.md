# GHA tracker: re-mine findings when a workflow YAML changes, and run the collector from cron

Date: 2026-12-08
Scope: `tools/gha_job_tracker.py`, `tools/gha_tracker_refresh_cron.sh` (new),
`tests/test_gha_job_tracker_yaml.py` (new)

## What was broken

1. **Findings outlived the workflow file that produced them.** A job's findings
   were mined once, from that run's log text. If the workflow YAML changed
   afterwards (a step removed, a dependency installed, a path fixed), the stored
   findings kept describing a job graph that no longer runs, and nothing in the
   tracker noticed.
2. **Refreshes depended on an agent session.** The collector only ran when
   somebody typed the command, so the 3-hourly audit dashboard could read a
   day-old log scan.
3. **Relative log paths resolved against the wrong checkout.** `run_jobs.log_path`
   is stored relative to the repo that collected it
   (`reports/gha_tracker/logs/<run>/<job>.log.gz`). The tool joined that onto its
   own module root, which for the cron worktree is a different checkout. Re-mining
   then deleted the job's findings and failed to re-read the text.

## What changed

- `workflows.yaml_sha` and `findings.yaml_sha` columns (with `ALTER` migrations).
  The workflow hash is the **sha256 of the file bytes**, so comments and
  whitespace count as edits.
- `yaml_hashes()` / `changed_workflow_files()` / `refresh_workflow_rows()`.
  Hashes are compared **before** the static upsert, otherwise each row would
  compare equal to itself and nothing would ever look changed. A file with no
  stored hash yet is *new*, not *changed*.
- `_remine_job()` / `remine_workflows()` / `remine()`: re-mine scoped to the
  changed workflow's jobs, reusing the stored log text. No API calls, no log
  re-download — the log is a fact about the run, not about the current YAML.
- `--remine-yaml-changed`: the same detector as a standalone mode, placed before
  the token check because it needs no token.
- `meta` keys `yaml_changed_at`, `yaml_changed_paths`, `yaml_changed_remine`.
- Report section "Findings mined under a superseded workflow file" — findings
  whose mine-time hash differs from the current file (top 15, plus the last
  change timestamp).
- `--summary PATH`: the collector's default SUMMARY.md lives in the checkout the
  tool was launched from, which for a worktree is not the checkout that owns the
  DB.
- **Log-path resolution fix**: `log_file_path()` resolves a relative
  `log_path` against `--logs-dir` (last two components: run id + job file) and
  falls back to the module root. `_remine_job()` now **keeps** existing findings
  when the log file cannot be read, returning `-1`; unreadable rows are counted
  and printed instead of silently deleted.
- `tools/gha_tracker_refresh_cron.sh`: cron wrapper. Resolves `GH_TOKEN` via
  `gh auth token` (nothing secret in the crontab or the log), takes
  `/tmp/gha_tracker_db.lock` so the peer-merge cron never writes mid-collection,
  waits up to 10 minutes for the lock, and passes extra args through.

## Evidence

Collection pass through the wrapper, 2026-12-08T13:44:13Z → 13:45:23Z:

```
418 workflow files; DB .../reports/gha_tracker/gha_job_tracker.sqlite3
api calls used: 966
collector exit 0
```

Change detection on a copy of the live DB (one workflow's stored hash replaced
with a fake old value; no token in the environment):

```
418 workflow files; 1 changed since last pass; remined 2 jobs -> 0 findings
meta: yaml_changed_paths '["2hour_challenge.yml"]'
      yaml_changed_remine '{"jobs": 2, "findings": 0}'
findings whose hash differs from the current file: 0
```

The log-path bug, measured on the live DB before the fix:

```
findings before remine: 485 (123 carrying a yaml_sha)
remine: 2550 job rows, 530 whose log path did not resolve -> 343 findings
findings after: 353   # 132 got deleted and could not be re-read
```

After the fix, the same remine is idempotent and no longer destructive:

```
remined 2020 jobs -> 343 findings; 530 job(s) kept their findings (log file not readable)
findings: 353 (344 carrying a yaml_sha)
```

The 132 rows are gone for good: their log files are not on disk under any
checkout (530 stored paths, 2020 readable), so there is no text to re-verify
them against. The fix stops the loss from recurring; it cannot undo it.

## Cron

Installed (backup of the previous crontab in `/tmp/crontab_backup_20261208T*`):

```
# GHA tracker collector refresh — hourly, independent of any agent session
20 * * * * /bin/bash /home/eaguiar2015/gha_tracker_watch/tools/gha_tracker_refresh_cron.sh >> /home/eaguiar2015/gha_tracker_watch/collector.log 2>&1
```

The peer-merge line's lock was moved from `/tmp/gha_peer_merge.lock` to
`/tmp/gha_tracker_db.lock` so the two writers serialise.

Verified the cron *environment*, not just the command: a temporary
`* * * * *` entry firing the wrapper with `--report` ran at 13:54:01 as
`pid 3327680` and wrote SUMMARY.md (rc 0); the temporary entry was then removed.

The first real hourly tick at 14:20:01 was **skipped**, because the peer-merge cron
happened to hold the shared lock one second in (`flock -n`). Losing a whole hour to
a merge that takes seconds is the wrong trade, so the collector now waits
(`flock -w 600`) while the 5-minute merge keeps skipping. Verified by holding the
lock for 6 seconds:

```
2026-12-08T14:52:53Z waited 5s for /tmp/gha_tracker_db.lock
2026-12-08T14:52:53Z collector start (--report) pid 3495316
2026-12-08T14:52:53Z collector exit 0
```

## Tests

`python3 -m pytest tests/test_gha_job_tracker.py tests/test_gha_job_tracker_cache.py tests/test_gha_job_tracker_yaml.py -q -p no:debugging`

```
34 passed in 0.32s
```

The YAML suite covers hash detection, the changed-vs-new distinction, re-mine
scoping, provenance stamping, relative-path resolution against `--logs-dir`,
retention of findings whose log is unreadable, and `--remine-yaml-changed`
making no API calls.

## Limitations

- No peer snapshot has ever landed in `reports/gha_tracker/share/`, so
  cross-machine merging is still unexercised on real data.
- Findings from jobs whose logs are missing keep their old `yaml_sha`; they are
  correct-but-unverified, and the report labels them only via the superseded-file
  section, not as unreadable.
- The cron wrapper runs from the `fix/gha-tracker-log-reuse` worktree. Checking
  out a different branch there changes what the schedule executes.
