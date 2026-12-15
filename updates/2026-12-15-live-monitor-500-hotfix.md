# 2026-12-15 — live-monitor 500 hotfix (undefined `_lm_cred` after PR #2388 deploy)

## What broke

PR #2388 changed `live-monitor/api/{spike_scanner,pair_fingerprint,goldmine_tracker}.php`
to call `_lm_cred('ADMIN_API_KEY', ...)` unconditionally after `require db_config.php`,
assuming the repo `db_config.php` (which defines `_lm_cred`) is deployed.

`torontoevent-deploy-live-monitor.yml` **generates** `live-monitor/api/db_config.php`
from secrets for both torontoevent.net and findtorontoevents.ca; the generated file
does **not** define `_lm_cred` and has no `$ADMIN_API_KEY`. Deploy run 49593679790
(uploads succeeded, verify failed on *separate* 1045) left the endpoints returning
HTTP 500 empty body on both hosts (`spike_scanner.php?action=status`,
`goldmine_tracker.php?action=dashboard`, `pair_fingerprint.php?action=status`).

## Fix

- `live-monitor/api/{spike_scanner,pair_fingerprint,goldmine_tracker}.php`: resolve
  the admin key as `$ADMIN_API_KEY` if set, else `_lm_cred()` if it exists, else
  `getenv()` — no fatal when the generated `db_config.php` is deployed.
- `.github/workflows/torontoevent-deploy-live-monitor.yml`: pass
  `LIVE_MONITOR_KEY` into both generated `db_config.php` files as `$ADMIN_API_KEY`.
- PHP 5.2-safe (only `isset`/`function_exists`/ternary).

## Verification

- `php -l` clean on all four PHP files.
- Simulated generated config without `_lm_cred`: literal `$ADMIN_API_KEY` path wins;
  absent all sources returns `''` (no fatal).
- `actionlint -shellcheck=` clean; full actionlint warnings are pre-existing shellcheck
  style items in the verify step.
