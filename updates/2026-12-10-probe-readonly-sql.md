# Probe can now answer "is it the code or the data?"

**Date:** 2026-12-10

`ops-db-egress-probe.yml` already reported the egress IP, DNS, TCP reachability and the login verdict.
Two more capabilities, both needed to triage `sports_edge_finder`:

- `password_source`: `mysql_password` (default) or `json_sportsbet`, which reads
  `fromJSON(secrets.DB_PASSWORDS_JSON).sportsbet` - the secret the fixed resolver now prefers.
- `sql`: an optional statement executed after login, with a **read-only guard** that refuses anything
  not starting with `SELECT` (exit 2), so the probe can never mutate production data.

## Verification

`yaml.safe_load` parses; the five dispatch inputs are `db_user, db_name, password_source, sql,
expect_login`; the job lists six steps in order; all five `PYEOF` heredocs compile.

## Why it matters

`worldclass-intelligence`/`alpha-engine-live` now connect to `ejaguiar1_sportsbet` but log
"No odds rows from DB; edges empty." Without a way to run a `SELECT COUNT(*)` against that schema, the
next step would be guesswork: an empty table, a stale window, or a broken query all look identical from
the outside.
