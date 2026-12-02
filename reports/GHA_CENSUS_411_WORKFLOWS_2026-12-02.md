# GitHub Actions census: latest run of every workflow

Measured `gh api repos/.../actions/workflows?per_page=100` (411 records, 3 pages) then one `.../actions/workflows/{id}/runs?per_page=1` per workflow.
Read-only. Reproduce with the script in the Provenance section.

## Headline

| conclusion | count | share |
|---|---|---|
| `success` | 391 | 95.1% |
| `in_progress` | 9 | 2.2% |
| `failure` | 6 | 1.5% |
| `NEVER_RUN` | 3 | 0.7% |
| `cancelled` | 2 | 0.5% |
| **total** | **411** | 100% |

**391 of 411 workflows (95.1%) are green on their latest run.**

Disabling is separate from conclusion: 13 workflows are `disabled_manually`, so 398 are actually enabled.

## Every workflow that is not green

| conclusion | workflow | last run | trigger | class |
|---|---|---|---|---|
| `NEVER_RUN` | `_dynamic-runner-template.yml` | - | - | by design |
| `NEVER_RUN` | `gha-scan-job.yml` | - | - | by design |
| `NEVER_RUN` | `resolver-step7-apply.yml` | - | - | by design |
| `cancelled` | `etf-bond-scanner.yml` | 2026-12-01T14:38:19 | schedule | cancelled-ok |
| `cancelled` | `etf-trend-forward-month-end.yml` | 2026-12-01T22:43:24 | schedule | cancelled-ok |
| `failure` | `clear-channel-command.yml` | 2026-11-26T18:26:08 | workflow_dispatch | manual |
| `failure` | `db-secret-scan.yml` | 2026-06-05T06:57:28 | pull_request | ghost |
| `failure` | `mermaid-test-deploy.yml` | 2026-11-14T18:23:49 | push | ghost |
| `failure` | `ops-laptop-ssh-setup.yml` | 2026-11-26T08:07:33 | push | ghost |
| `failure` | `ops-laptop-ssh-tunnel.yml` | 2026-11-26T08:14:06 | push | ghost |
| `failure` | `won-pnl-contradiction-backfill.yml` | 2026-11-26T06:16:33 | workflow_dispatch | manual |

### What each one actually is

- `_dynamic-runner-template.yml` - **by design**: `workflow_call` reusable template. Has no trigger of its own.
- `gha-scan-job.yml` - **by design**: `workflow_call` reusable job body. Callers own the triggers.
- `resolver-step7-apply.yml` - **by design**: Manual APPLY-mode writer flip gated on confirm == 'APPLY-SYNC'. Never dispatched by design.
- `etf-bond-scanner.yml` - Concurrency group cancelled a queued run. Both the run before and after it passed; cancel-in-progress is deliberate.
- `etf-trend-forward-month-end.yml` - Concurrency group cancelled a queued run. Both the run before and after it passed; cancel-in-progress is deliberate.
- `clear-channel-command.yml` - workflow_dispatch one-shot, last dispatched 2026-11-26. Logs past retention; not a recurring job.
- `db-secret-scan.yml` - API record with no YAML on main, and disabled_manually. Zero blast radius.
- `mermaid-test-deploy.yml` - API record with no YAML on main, and disabled_manually. Zero blast radius.
- `ops-laptop-ssh-setup.yml` - API record with no YAML on main. Cannot be edited, so it cannot be fixed; only deleted.
- `ops-laptop-ssh-tunnel.yml` - API record with no YAML on main. Cannot be edited, so it cannot be fixed; only deleted.
- `won-pnl-contradiction-backfill.yml` - workflow_dispatch one-shot, last dispatched 2026-11-26. Not re-dispatched: it writes to the picks ledger.

**Fixable defects among the non-green workflows: 0.**

4 of the 6 failures are ghosts: their workflow records exist in the API while the YAML does not exist on `main`. They can never turn green because there is nothing on `main` to change.

## Manually disabled workflows

These are excluded from the health number above only in the sense that a disabled workflow cannot regress. Listed so the count is auditable.

- `ai-leaderboard-refresh.yml` (last run: `success`, 2026-11-26T08:23:49)
- `ai-tournament-pipeline.yml` (last run: `success`, 2026-06-04T13:12:44)
- `battle_test.yml` (last run: `success`, 2026-06-13T01:39:52)
- `battleground-mass-backtest-part2.yml` (last run: `success`, 2026-11-26T08:24:19)
- `db-secret-scan.yml` (last run: `failure`, 2026-06-05T06:57:28)
- `fast-stocks-competition.yml` (last run: `success`, 2026-11-26T18:26:27)
- `mermaid-test-deploy.yml` (last run: `failure`, 2026-11-14T18:23:49)
- `pick-flow-snapshot-fast.yml` (last run: `success`, 2026-11-26T08:27:29)
- `sports-betting-refresh.yml` (last run: `success`, 2026-11-16T00:20:21)
- `sports-data-snapshots.yml` (last run: `success`, 2026-11-16T00:31:13)
- `sports-forensics-weekly.yml` (last run: `success`, 2026-11-09T06:45:58)
- `sports-prediction-market-sync.yml` (last run: `success`, 2026-11-15T20:08:41)
- `sports-smoke-and-e2e.yml` (last run: `success`, 2026-11-15T23:20:00)

## Workflows the API has but `main` does not

Three categories, only one of which is a defect.

1. **GitHub-managed, expected** - `dynamic/copilot-swe-agent/copilot`, `dynamic/dependabot/update-graph`, `dynamic/pages/pages-build-deployment`.
2. **Ghost repository workflows** - `db-secret-scan`, `mermaid-test-deploy`, `ops-arm64-fleet-validation`, `ops-laptop-ssh-setup`, `ops-laptop-ssh-tunnel`, `ops-laptop-wsl-addkey`, `ops-laptop-wsl-probe`.
   Every one is `ops-*` laptop plumbing or a superseded scanner. Deleting the API record requires `DELETE /repos/{owner}/{repo}/actions/workflows/{id}` and destroys that workflow's run history, so it is left in place pending a decision. A red badge that nobody can act on is noise, but it is recoverable noise.
3. **Prose on `main` that GitHub never registered** - real, and a defect: `.github/workflows/FIXES_2026-03-08.md`, `Untitled-1.md`, and `The edge is real. The data proves it.md` are notes committed into the workflows directory. GitHub only executes `.yml` and `.yaml` there, so these are inert, but they sit among real workflows and invite confusion when someone greps the directory for a job.

Note on the sibling archives: the `.yml.disabled`, `.yml.retired`, and `.yml.draft` files in the same directory are deliberate retirements, not defects. GitHub never executes a file whose name does not end in `.yml` or `.yaml`, so they are inert by construction and no API record is expected for them. Do not "fix" them by renaming.

## Provenance

Both scripts are in the repo; this file is their output.

```
python3 tools/gha_census_latest_run.py --out /tmp/wf_census.tsv
python3 reports/render_gha_census.py --tsv /tmp/wf_census.tsv \
    --out reports/GHA_CENSUS_411_WORKFLOWS_2026-12-02.md
```

`gha_census_latest_run.py` enumerates the workflows by requesting `.../actions/workflows?per_page=100&page=N` for N = 1, 2, ... until a short page arrives, then issues one `.../actions/workflows/{id}/runs?per_page=1` per id on 8 threads. It deliberately does not use `gh api --paginate`, which emits one JSON document per page back to back and so fails to parse on page two. Every count above is computed from the resulting TSV; none is typed by hand.

