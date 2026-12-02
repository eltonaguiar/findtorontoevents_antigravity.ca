# GHA fleet protocol — cadence registry

Staleness in this fleet used to be judged by eye, which produced false alarms:

- a workflow declaring a 15-minute cron in a **commented-out** line while the
  live cron was every 6 hours;
- workflows whose crons are **fixed July-2026 dates** that can never fire again;
- **monthly and weekday-only** crons collapsing to a 24h default and showing as
  permanently stale;
- **path-filtered** push workflows whose last run is legitimately on an older SHA.

`scripts/gha_cadence_registry.py` replaces guessing with measurement. It parses
the declared schedule from `.github/workflows/*.yml` (comments stripped, so a
commented-out cron is never a live schedule), fetches each workflow's recent run
history from the GitHub API, and reports the ratio between the two.

## Run it

```bash
export GITHUB_TOKEN=...   # PAT; ~412 workflow-run calls per full pass, 5000/h budget
python scripts/gha_cadence_registry.py --repo eltonaguiar/findtorontoevents_antigravity.ca
# quick check:
python scripts/gha_cadence_registry.py --repo <owner/repo> --limit 20 --runs 10
```

Outputs:

- `reports/gha_cadence.json` — machine-readable rows (`workflow`, `path`,
  `triggers`, `declared_hours`, `observed_median_hours`, `observed_max_gap_hours`,
  `last_success_age_hours`, `drift_ratio`, `flags[]`).
- `reports/gha_cadence.md` — drift table sorted by `drift_ratio` desc.

The script prints its **API call count** at the end so the 5000/h budget is never
silently exceeded. `--limit N` caps the workflows inspected; `--sleep S` throttles
between calls. It never fetches logs.

## Reading `drift_ratio`

`drift_ratio` = observed median gap between run creations ÷ declared interval.

| drift_ratio | Meaning |
|---|---|
| `≈ 1.0` | On cadence. Cron jitter and queue congestion land here. |
| `< 1.0` | Fires **more** often than declared — usually push/PR/manual runs mixed in. Not staleness. |
| `1.0 – 3.0` | Healthy. Gaps from skipped runs or a slow runner; watch, don't page. |
| `≥ 3.0` | **Drift.** It is firing at least 3x less often than it claims (flag `DRIFT_GT_3X`). |
| `≥ 10.0` | Effectively dead. Treat the schedule as a lie. |
| `—` (no ratio) + `DECLARED_NEVER_OBSERVED` | Declared a schedule, has **zero** recorded runs. |

## What to do at 3x vs 10x

**At 3x** — the schedule is wrong or not firing as written. Open the file and diff
the live `on.schedule` against the actual run history in the Actions tab:

1. Is the real cron a **commented-out line** and the live one longer? Uncomment the
   intended cron (or fix the comment so it stops lying).
2. Is the cron a **fixed date** (`18 21 18 7 *`) that already passed? It can never
   fire again — remove it or replace it with a recurring schedule.
3. Is the cron **syntax GitHub silently rejects** (e.g. hour `24`, 6 fields)?
   Fix the expression.

**At 10x (or `DECLARED_NEVER_OBSERVED`)** — the workflow is dead weight. Disable or
delete it, and remove any monitoring that treats it as alive. A schedule nobody
needs should not exist in the fleet.

## The case a last-run dashboard cannot see

`last_success_age_hours` is the failure-shaped staleness. A workflow can be **on
cadence** (`drift_ratio ≈ 1.0`) yet have a very old `last_success_age` because every
recent run **failed** — a "last run time" dashboard shows green "ran 5 minutes ago"
while the job has been broken for days. The flag `LAST_SUCCESS_STALE` marks exactly
this. When you see it, fix the **job**, not the cron.

## Flags emitted

`DECLARED_NEVER_OBSERVED`, `DRIFT_GT_3X`, `ONEOFF_DORMANT`, `PATH_FILTERED`,
`MANUAL_ONLY`, `DISABLED`, `LAST_SUCCESS_STALE`.
