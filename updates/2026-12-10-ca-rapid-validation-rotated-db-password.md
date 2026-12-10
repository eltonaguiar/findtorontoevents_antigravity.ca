# findtorontoevents.ca rapid_validation: the DB password was rotated, the PHP still had the old literal

**Date:** 2026-12-10

## Diagnosis (completed)

`https://findtorontoevents.ca/rapid_validation/api/run_validation.php` returned `{"ok":false,"error":"Database connection failed"}`
and the status endpoint `{"ok":false,"db":"unavailable"}` — honest after #2002/#2006/#2008, but still failing.

Tested directly against `mysql.50webs.com` from this workstation (a host with ordinary outbound MySQL):

| credentials | result |
|---|---|
| `ejaguiar1_stocks` + the password committed in the PHP | **1045 Access denied** for `ejaguiar1_stocks@<ip>` |
| `ejaguiar1_stocks` + the current rotated password | **OK** — 465 tables, `CURRENT_USER() = ejaguiar1_stocks@%` |
| `ejaguiar1_sportsbet` + current password | OK — 49 tables |
| `ejaguiar1_backtests` + current password | OK — 18 tables |

So the account and grants are fine and the host is reachable. **The committed literal is stale.** This also corrects the theory recorded
in #1917 ("MySQL 1045 from rotating runner IPs — needs host grants"): it was never grants, it was an old password. Anywhere a credential is
read from a secret it works; anywhere the literal is used it 1045s.

## Fix

`rapid-validation-CLAUDECODE_Feb152026.yml` now writes `rapid_validation/api/db_config.php` at deploy time from repository secrets
(`RAPID_VALIDATION_DB_USER`, `RAPID_VALIDATION_DB_PASS`), **before** the upload loop, so it is deployed alongside the other `api/*.php`
files. The endpoints already `require_once` that file (#2006), so no PHP change was needed here.

If the secrets are absent the step emits an explicit warning and skips generation — the endpoint then falls back to the stale literal and
fails, which is the honest outcome, rather than an empty deploy pretending to be configured.

No credential value is written to the repository: the file is generated in the runner's workspace and uploaded over FTP.

## Verification

- Workflow YAML parses (1 job, 5 steps); the deploy `run:` block passes `bash -n`.
- The generation command executed locally with test values; the produced `db_config.php` passes `php -l` and resolves
  `DB_HOST=mysql.50webs.com`, `DB_USER=ejaguiar1_stocks`, `DB_NAME=ejaguiar1_stocks` with a 13-character password (value not printed).
- Live verification is the next dispatch of the workflow: expected `ok:true` and `db:"connected"` from the `.ca` status endpoint.

## Note

`RAPID_VALIDATION_DB_PASS` / `RAPID_VALIDATION_DB_USER` were added as repository secrets, and `THE_ODDS_API_KEY` was set at the same time
so #1972's revival path has a key when the owner chooses to re-enable that workflow.
