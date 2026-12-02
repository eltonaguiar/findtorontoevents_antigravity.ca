# backtest-trades-import: the importer skipped the canonical credential resolver

**Date:** 2026-12-02
**Files:** `audit_trail/import_backtest_trades.py`, `.github/workflows/backtest-trades-import.yml`
**Runs:** `46800251999` (1054), `46801086151` (1045 as `ejaguiar1_stocks`), `46801520169` (1045 as `runner`)

Three red runs, three different errors at the same step. The chain:

1. **`1054 Unknown column 'id'`** — pre-flight hard-coded `MAX(id)`. Fixed by resolving the
   marker from `information_schema` (#1300). It did not reproduce 40 minutes later, so the
   column existed on the second run; the assumption is still gone.
2. **`1045 ... user 'ejaguiar1_stocks'@'130.131.207.200' (using password: YES)`** — the job
   exported `DB_USER_BACKTESTS`/`DB_PASS_BACKTESTS`/`DB_NAME_BACKTESTS`, but the importer
   read `BACKTESTS_DB_USER`/`BACKTESTS_DB_PASS`/`BACKTESTS_DB_NAME`, so it fell through to
   the literal default password `"stocks"` (#1302 added the aliases).
3. **`1045 ... user 'runner'@'20.84.159.199' (using password: NO)`** — the aliases hit
   secrets that do not exist, and GitHub renders an undefined secret as `""`. An env var
   set to `""` is not "unset" to `os.getenv(name, default)`, so the importer used user `""`
   and password `""`; pymysql then connected as the OS user (`runner`) with no password.

## Root cause

`import_backtest_trades.py` had its own credential logic with a hard-coded fallback
password, while `tools/db_env.py` is the repository's canonical resolver (it understands
`DB_PASSWORDS_JSON` and every legacy alias, and deliberately prefers the verified names
over the stale ones). The workflow's **pre-flight step already used `tools.db_env`** — which
is why the pre-flight authenticated successfully on every one of those runs while the very
next step could not.

## Fix

`import_backtest_trades.py` now:

- treats a blank env value as unset (`_env()`), so an undefined secret can never win over a
  real default again;
- resolves host/port/user/password/database through `tools.db_env.get_backtests_creds()`
  when the env vars are absent or blank, keeping explicit non-blank env vars as the
  override;
- drops the hard-coded `"stocks"` password default entirely.

Net effect: the import step authenticates exactly the way the pre-flight does.

## Verification

- `py_compile` clean.
- Blank-env simulation (the CI shape: `BACKTESTS_DB_USER=`, `BACKTESTS_DB_PASS=`,
  `BACKTESTS_DB_NAME=`, `AUDIT_DB_HOST=`): resolves `user=ejaguiar1_backtests`,
  `database=ejaguiar1_backtests`, non-empty password, host `mysql.50webs.com` — instead of
  `user="" password=""`.
- Explicit env still wins: `AUDIT_DB_USER=explicit_user AUDIT_DB_PASS=explicit_pw` →
  `user=explicit_user`.
- Live proof: the following dispatch must reach `Import` and log a successful connection
  rather than 1045.
