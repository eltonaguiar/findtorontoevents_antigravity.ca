# Fix: gha-quality-framework Q8 gate — jobs missing timeout-minutes (2026-12-09)

## What was broken
`gha-quality-framework` failed on main 5/20 recent runs at step
`quality :: Gate on NEW blocking violations (baseline)` (exit 1). The NEW Q8 violations were
jobs without `timeout-minutes` in three workflows:
- `.github/workflows/torontoevent-backtest-and-deploy.yml` (job `schedule-fields`)
- `.github/workflows/worldclass-intelligence.yml` (job `schedule-fields`)
- `.github/workflows/worldclass-pipeline.yml` (job `schedule-fields`)

Each `schedule-fields` job is a reusable-workflow call (`uses: ./.github/workflows/_schedule-fields.yml`)
with no `timeout-minutes`.

## Change
Added `timeout-minutes: 5` to the `schedule-fields` job in each of the three files.
The gate was NOT weakened — the workflows were brought into compliance.

## Verification
- PR CI (this pull request) should show `gha-quality-framework` green (Q8 cleared).
- Diff is 3 added lines (one per file); no other logic touched.
