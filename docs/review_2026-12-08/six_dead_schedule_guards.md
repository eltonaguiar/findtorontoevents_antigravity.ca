# Six dead schedule guards: the branch could not run, the workflow still went green

**Date:** 2026-12-08
**Finding:** `DEAD_SCHEDULE_GUARD` (registry census, issue #1551 comment 7507630636)
**Gate:** `.github/workflows/schedule-guard-gate.yml` + `scripts/schedule_guard_lint.py`

## What was broken

Every flagged guard compared the *whole cron string* against a literal, and every
workflow's crons had been shifted off minute 0 to dodge top-of-hour congestion. The
literal kept the old minute, so the branch never matched again.

| workflow | declared crons | guard literal | branch that never ran |
|---|---|---|---|
| `automated-reporting.yml` | `40 8 * * *`, `40 9 * * 1` | `0 9 * * 1` | Monday weekly report |
| `kimi-feb172026-live.yml` | `32 */2`, `32 */4`, `32 0 * * *` | `0 0 * * *` | midnight optimize pass |
| `smart-money-tracker.yml` | `20 11 * * 1-5`, `20 14 * * 0` | `0 14 * * 0` | **Sunday 13F run** |
| `torontoevent-backtest-and-deploy.yml` | `22 6 * * *`, … | `0 6 * * *` | daily 06:00 backtest |
| `worldclass-intelligence.yml` | `30 11 * * 1-5`, `55 14 * * 0` | `0 14 * * 0` | **Sunday validation steps** |
| `worldclass-pipeline.yml` | `45 20 * * 1-5`, `8 15 * * 0` | `0 15 * * 0` | **Sunday validation job** |

The census patterns missed one more of the same shape, because it used `contains()`
rather than a comparison:

| `claude-gainer-tracker.yml` | `15 */4`, `15 13`, `1 6 * * 0` | `contains(schedule, '0 6 * * 0')` | **Sunday weekly retrain** |

A skipped job is not a failed job: the run is green, the run feed shows nothing, and
the only place the defect is visible is the census' guard-vs-cron diff.

## Why the fix is not "edit the six literals"

Matching today's crons would recreate the defect the next time someone shifts a
minute. The guards now branch on **parsed fields** resolved once:

* `scripts/schedule_fields.py` parses the firing cron into `minute/hour/dom/month/dow`
  (plus `is_sunday` / `is_weekday` / `slot` / `valid`) and unit tests pin its behaviour.
* `.github/workflows/_schedule-fields.yml` is a `workflow_call` resolver; each of the
  seven workflows declares it as a job and adds it to the guarded job's `needs:`.
* The guards read `needs.schedule-fields.outputs.dow` / `.hour`, e.g.

  ```yaml
  # before
  if: github.event.schedule == '0 14 * * 0' || github.event_name == 'workflow_dispatch'
  # after
  if: (needs.schedule-fields.outputs.dow == '0' && needs.schedule-fields.outputs.hour == '14') || github.event_name == 'workflow_dispatch'
  ```

A minute shift now changes `minute` only, and no guard reads `minute`.

## The gate

* `scripts/schedule_guard_lint.py` fails when a workflow compares a
  `github.event.schedule` literal it does not declare. It understands all four
  spellings in the estate: `== '…'`, `!= '…'`, the shell `[ "${{ … }}" = "…" ]`
  form, and `contains(github.event.schedule, '…')` (checked as a substring).
  The shell form is the one a strict `==` pattern misses — it is how two of the six
  guards were written; the looser pattern is kept, not relaxed.
* `.github/workflows/schedule-guard-gate.yml` runs the lint and the invariant tests on
  every `pull_request` and on pushes to `main` that touch workflows/scripts.
  `ci.yml` runs the same lint, so main is gated twice.
* `scripts/gha_workflow_audit.py` now imports the same scanner, so the daily report
  and the gate can never disagree about what a dead guard is.

## Evidence

* Before: `schedule_guard_lint.py` → **9 dead guard sites across 7 workflows**
  (the six above plus `claude-gainer-tracker.yml`; `smart-money-tracker.yml` has three
  sites, `worldclass-intelligence.yml` two).
* After: **0 dead across 418 workflows**; `tests/test_schedule_guard_invariant.py`
  (18 tests) asserts the invariant and that a minute shift does not change the branch.
* `torontoevent-backtest-and-deploy.yml` push run **47999691981**: the
  `schedule-fields / resolve` job ran and logged `schedule='' -> slot=dow=*/hour=*`
  (manual/push has no schedule), and the guarded `Run Tier 1 backtests` step executed.
* **Before**, scheduled run **47766432046** (2026-12-07T06:46:24Z, event `schedule`,
  cron `22 6 * * *`): job `backtest` green, step `Run Tier 1 backtests` → **skipped**.
* **After**, scheduled run **48003427671** (2026-12-08T06:35:04Z, event `schedule`,
  same cron): `schedule-fields / resolve` logged
  `schedule='22 6 * * *' -> slot=dow=*/hour=6`, and
  `Run Tier 1 backtests` → **success**. The previously-dead branch now executes.

## Residual risk

`kimi-feb172026-live.yml` distinguishes its overlapping crons by the *hour field
pattern* (`0`, `*/4`, `*/2`), not by clock time — those entries fire at the same
minute, so no parsed clock value can tell them apart. The guard therefore compares
the parsed `hour` field (`'0'` → optimize, `'*/4'` → validate, else scan). A minute
change is still harmless; changing `*/4` to another interval is a semantic change and
must update that branch, which the gate cannot infer.
