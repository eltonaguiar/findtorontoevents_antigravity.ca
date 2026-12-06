# AsterDEX Paper Trading: every hourly run skipped both jobs for 10 straight hours

**Date:** 2026-12-06
**Workflow:** `.github/workflows/asterdex-paper-trading.yml`
**Evidence:** run `47690389086` (19:16Z) and the nine before it — 10 consecutive `skipped` runs;
last actual trade `47632240401` (09:16Z, success).

## What was broken

`.github/workflows/asterdex-paper-trading.yml` declares two crons:

```yaml
- cron: '12 * * * *' # hourly: the trade job
- cron: '39 0 * * *' # midnight: the daily-summary job
```

and guards each job on `github.event.schedule`, which is the **exact cron string that
fired**. Commit `908fc3e2` ("fix(gha): align dead schedule guards to declared crons",
PR #1521) rewrote both guards to the hourly string:

```diff
-    if: github.event.schedule != '0 0 * * *'
+    if: github.event.schedule != '12 * * * *'
...
-    if: github.event.schedule == '0 0 * * *' || github.event_name == 'workflow_dispatch'
+    if: github.event.schedule == '12 * * * *' || github.event_name == 'workflow_dispatch'
```

That inverts the meaning of both. Under the hourly cron `schedule` **is** `'12 * * * *'`,
so:

1. `trade` — guard is `!= '12 * * * *'` → **false** → skipped;
2. `daily-summary` — guard is true (same string), but it declares `needs: trade`, and
   `needs:` defaults to `if: success()`, which a **skipped** dependency fails → skipped.

Both jobs skip, GitHub reports the whole run as `skipped`, and no failure counter,
alert, or digest entry fires: a skipped run is not a red run. The paper-trading
system silently stopped trading.

The pre-#1521 guard was not "dead" either — it was comparing against the *old*
midnight string, which stopped matching when the cron was re-staggered to `39 0 * * *`
in #1471. The right repair was to follow the rename (`!= '39 0 * * *'`), not to point
the guard at the hourly slot.

## What changed

```diff
-    if: github.event.schedule != '12 * * * *'
+    if: github.event.schedule != '39 0 * * *'
...
-    if: github.event.schedule == '12 * * * *' || github.event_name == 'workflow_dispatch'
+    if: always() && (github.event.schedule == '39 0 * * *' || github.event_name == 'workflow_dispatch')
```

`always()` is the second half of the fix: with `needs: trade` and `trade` intentionally
skipped at midnight, the summary could only ever run on a manual dispatch — its own
midnight slot has never run since it was split out (2026-12-02).

## Verification

- Parsed trigger and guards back from the YAML: `crons: ['12 * * * *', '39 0 * * *']`,
  `trade -> != '39 0 * * *'`, `daily-summary -> always() && (== '39 0 * * *' || workflow_dispatch)`.
- Added `tests/test_asterdex_schedule_guards.py`, which asserts the *properties*, not the
  strings: the trade job never excludes a non-midnight cron, the summary targets the
  midnight cron and carries `always()`, and **every declared cron has at least one job
  eligible to run on it** (the skipped-everything failure mode).
- `python3 -m pytest tests/test_asterdex_schedule_guards.py -q` → passed.

Not verifiable locally: the actual cron firing. The next `:12` hourly run should show
`trade` **success** and `daily-summary` **skipped** under the hourly cron, and the
`39 0` run should show `trade` skipped + `daily-summary` success.
