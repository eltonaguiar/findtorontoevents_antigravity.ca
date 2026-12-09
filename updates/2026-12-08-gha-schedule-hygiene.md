# GHA Schedule Hygiene & Cron Collision Staggering (2026-12-08)

## What was broken
1. `discord_status.yml` had an active hourly cron (`33 * * * *`) despite its name containing `(DISABLED)` and its Discord webhook secret being intentionally commented out.
2. `poc-picks-checkpoint.yml` had July-2026-only crons (`18 21 18 7 *`, `18 21 20 7 *`) that are past their window.
3. 21 inert `.disabled`/`.retired`/`.draft` files sat alongside active `.yml` files in `.github/workflows/`.
4. Minute `:32` had 8 hourly+ cron workflows firing simultaneously.

## What changed
- Retired schedules on `discord_status.yml` (renamed off `(DISABLED)`, kept `workflow_dispatch`) and `poc-picks-checkpoint.yml` (dispatch-only).
- Moved all 21 inert `.disabled`/`.retired`/`.draft` files into `.github/workflows/disabled/` with a `README.md` (pure `git mv`, history preserved).
- Staggered 3 phase-arbitrary workflows off `:32` (`audit-impact-tracker` -> `:07`, `sidecar-status-update` -> `:47`, `copy-trader-forward-test` -> `:17`), reducing `:32` from 8 to 5 (repo max now 7).

## Verification
- All 421 top-level `.github/workflows/*.yml` files validated with `yaml.safe_load`.
- Confirmed `etf-trend-forward-month-end.yml` "missing Dec 7 slot" was a false positive (cron is Tue-Sat, Dec 7 was Monday) — left untouched.
