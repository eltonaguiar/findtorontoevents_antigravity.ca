# Hosted-runner half of the DB egress probe (2026-12-21)

## What was broken

Whether GitHub-hosted runners can log in to `mysql.50webs.com` is unknown.
The header of `ops-db-egress-probe.yml` says the MySQL grant is host-scoped
and that hosted runners get `1045 Access denied for user 'ejaguiar1_stocks'@'<rotating IP>'`
(issue #1917), so every workflow that reads a DB secret has stayed on the
self-hosted `gx10` runner. That note records one failure from one runner
address at one time. No workflow re-measures the claim, and the gx10 queue
has been over 100 runs deep, so PR checks on it are cancelled after hours of
waiting. The only existing probe runs on `[self-hosted, gx10]`, whose fixed
address is the one case that was never in question.

## What changed

- Added `.github/workflows/ops-db-egress-probe-hosted.yml`: the login step of
  the gx10 probe, run on `ubuntu-latest`. It is `workflow_dispatch` only, with
  `permissions: contents: read` and `timeout-minutes: 10`, and takes the same
  `db_user`, `db_name` and `password_source` inputs with the same defaults.
  It prints the runner's egress IP, then `LOGIN: OK` or `LOGIN: FAIL` with the
  server's error text, and exits 0 either way. It prints no password.
- No existing workflow, variable or run was changed. `ACTIONS_RUNNER_LABEL`
  still routes every workflow that reads it.

## How it was verified

- `actionlint` 1.7.7 and `yaml.safe_load` pass on the new file.
- Dispatched on `main` with `db_user=ejaguiar1_stocks`, `db_name=ejaguiar1_stocks`,
  `password_source=mysql_password`. No hosted run of this probe has reached a
  login, so it has no `LOGIN:` line to report.
- The first hosted runs (50884710749, 50884715149) never reached a login. The
  hosted image has no `mysql-connector-python` and `pip install --user` fails
  on it, and `fromJSON()` on the absent `DB_PASSWORDS_JSON` failed the run at
  template expansion. The probe now parses the raw JSON secret inside the step,
  so a missing secret reports `password_present=False` instead of failing the run.
- Run 50887964344 still could not install `mysql-connector-python` on the
  hosted image (Ubuntu 26.04, Python 3.14).
- Run 50890773606, after the probe switched to `pymysql`, is the measured
  result on the hosted image: pip reported `Successfully installed
  pymysql-1.2.4` and the import in the same step failed with
  `INSTALL: FAIL No module named 'pymysql'`. That install is not shown to
  work on the hosted image; the cause of the mismatch was not determined.
- A GitHub-hosted login to `mysql.50webs.com` is demonstrated by
  `forward-observations-ingest.yml` run 50872187387, which installed its driver
  and connected to the stocks database from `ubuntu-latest`.
- `password_source=json_sportsbet` reads `DB_PASSWORDS_JSON`, which is not
  among the repository's secrets; the run for it reports
  `password_present=False` and cannot measure a login until that secret exists.
