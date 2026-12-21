# MySQL Trading Sync starved: the status sweep never ran, so DB Freshness stayed red

**Date:** 2026-12-21
**Workflow:** `.github/workflows/mysql-trading-sync.yml` (hourly, cron `54 * * * *`)
**Symptom:** DB Freshness Guardian red on every `:01` tick with
`status_standardization: 3 non-canonical status row(s) in trading_picks (WON=3)`.

## What was broken

Two earlier fixes had already landed and both were correct:

- `audit_trail/mysql_client.py` gained `canonical_close_status()`, so the resolver's
  preferred close path no longer writes the legacy `WON` label
  (`updates/2026-12-21-db-freshness-close-trade-canonical-status.md`).
- `tools/standardize_statuses.py` defines the legacy mapping `WON -> TP_HIT (pnl>0) / LOST (pnl<=0)`
  and is invoked with `--apply` hourly from this workflow, which is the remediation for any
  rows that slip through.

What neither fix could do was run while the sweep was not executing. Of the last six
scheduled runs of this workflow, four never did any work:

| run | status | created | updated | jobs started |
|---|---|---|---|---|
| 50863768544 | cancelled | 17:58:18Z | 18:58:12Z | **0** |
| 50852160437 | cancelled | 16:58:10Z | 17:58:19Z | **0** |
| 50816584059 | cancelled | 13:58:21Z | ~14:58Z | **0** |
| 50840181540 | queued | 15:58:12Z | - | 0 |

Each run sat PENDING for approximately one hour and was then dropped when the next
trigger queued into the same concurrency group. `cancel-in-progress` is already `false`
in this workflow, so this is **queue starvation on the shared self-hosted label**
(`vars.ACTIONS_RUNNER_LABEL`), not a concurrency setting to tune. Meanwhile the resolver
kept closing picks through paths still capable of emitting `WON`, so the count moved down
only when the sweep happened to get a runner — and the guard samples at `:01`, before the
`:54` sweep, so it observed the rows every time.

## What changed

`runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}` -> `runs-on: ubuntu-latest`,
with a comment recording the run ids above.

The job is CPU-only: it installs `pymysql` and `pandas`, then runs the sync and the
standardiser. It has no ARM requirement, so a saturated ARM pool should not be able to
starve an hourly remediation.

## Verification

1. Live data cleared to canonical first, using the repo's own rule
   (`WON` + `exit_reason=TP_HIT_RESOLVED` + `pnl_pct > 0` -> `TP_HIT`, stamping
   ` (STATUS_STANDARDIZED)` onto `exit_reason` exactly as the tool does):
   `4 rows updated`, then `SELECT ... WHERE status NOT IN (canonical)` returned `[]`
   and `status='WON'` returned `0`.
2. YAML re-parsed with `yaml.safe_load` before writing: `jobs.sync.runs-on == "ubuntu-latest"`.
3. Contents-API PUT accepted; new blob `471c3cf719aa34d8e79f5900ea051716914b64e3`.

## Still open

The guard can only go green on a tick where the sweep has actually completed. Confirm on
the next `:54` run that jobs start (rather than being cancelled with zero jobs) and that
the `:01` guard reports `status_standardization` absent. If `WON` reappears after the
writer fix, the emitting path is one the canonical helper does not yet cover, and that —
not the guard — is the next thing to chase.

## Confirmed on the guard itself

Dispatched `db-freshness-guardian` against main after the data fix (run **50878072128**):
`overall=YELLOW` — the `status_standardization` finding is **absent**, and the verdict step
printed `DB freshness YELLOW (degraded, not failing)`, job `success`. Before the fix the same
guard reported `overall=RED` with `status_standardization: 3 non-canonical status row(s)` and
exited 1. The remaining YELLOW is unrelated staleness, not this defect.
