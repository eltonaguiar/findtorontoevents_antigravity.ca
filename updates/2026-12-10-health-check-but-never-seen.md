# The health check has said CRITICAL since it was written, and nobody could see it

**Date:** 2026-12-10

## What was found

`system-health-check.yml` (cron `36 */2 * * *`) ran **green** while its own runtime output said:

```
Overall Status: CRITICAL
Critical Issues: 1
  - Forward tracking DB missing
Check Details:
  forward_database: CRITICAL
  ml_models: WARNING
  workflows: OK | data_pipeline: OK | core_modules: OK | imports: OK
```

Two defects compounded:

**1. The check could never pass.** It tested `os.path.exists('forward_tracking.db')` — a path that exists
**nowhere** in the repository (verified against the whole tree: 5 `.db` files, none named that), and it
assumed a `signals` table. The real forward data lives in `incubator/forward_test.db` with a
`forward_signals` table (3,585 rows). So the verdict was a permanent CRITICAL that carried no information.

**2. The verdict was invisible.** Nothing failed, and the only reaction was a Discord step gated on
`vars.DISCORD_ENABLED`. With Discord off, the CRITICAL went into a JSON file nobody reads and the run was
green — a textbook false success.

## Change

**Check 1** now resolves across known locations and both schemas:

```python
DB_CANDIDATES = [
    ('forward_tracking.db', 'signals', 'timestamp'),
    ('incubator/forward_test.db', 'forward_signals', 'entry_time'),
]
```

- a database found but unreadable → CRITICAL (unchanged semantics for a real fault)
- no database at any known path → **WARNING** with the checked paths named: a configuration gap, not a
  system outage
- the queries use the resolved table and time column, so the check actually inspects data

**New step** `Surface a CRITICAL verdict in the run UI`: emits
`::error title=system health <STATUS>::critical_count=…` on every run where the verdict is CRITICAL/ERROR,
and fails the job only when the repository variable `HEALTH_FAIL_ON_CRITICAL=true` is set. Default stays
observable-but-green because the remaining CRITICAL/ERROR causes are owner-side (DB grants); the moment
those clear, flipping the variable makes it hard.

## Verification

The embedded script was extracted and **executed against this repository**:

| | before | after |
|---|---|---|
| Overall Status | CRITICAL | **WARNING** |
| Critical Issues | 1 | **0** |
| forward_database | CRITICAL | **OK** |

`forward_database: OK` proves the check now finds and reads `incubator/forward_test.db`. `ml_models:
WARNING` is unchanged and honest. The GitHub outputs written are `status=WARNING critical_count=0
has_critical=false`.

`yaml.safe_load` parses; the job lists all eight steps in order with the new step's `if: always()` and its
three env keys wired to `steps.health.outputs`.

## Deliberately not done

I did not make CRITICAL fail by default. The health check's remaining warning sources are the same
owner-side credential issues tracked elsewhere, and turning them into permanent red would train everyone
to ignore it — the failure mode this change removes.
