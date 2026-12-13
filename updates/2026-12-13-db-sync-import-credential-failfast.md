# db-sync-to-mirror: fail fast on a missing import credential

**2026-12-13 · issue #2214 · PR (this branch)**

## What was broken

The `Deploy import runner to torontoevent.net` step of
`.github/workflows/db-sync-to-mirror.yml` substituted the import credentials
into `scripts/db_import_runner.php` with a silent fallback:

```python
db_user = os.environ.get('DST_DB_USER', 'admin')
db_pass = os.environ.get('DST_DB_PASS', '')
token   = os.environ.get('DB_SCRIPT_TOKEN', '')
```

The mirror (torontoevent.net) is a cPanel/MariaDB host with **no `admin` MySQL
account**. A missing or empty `TORONTOEVENT_DB_USER` therefore did not fail the
job — it deployed a runner whose login is guaranteed to be refused
(`SQLSTATE[HY000] [1045] Access denied … (using password: YES)`) on all ten
databases, only *after* the workflow had already spent minutes on the export.
A wrong default that can never succeed wasted the run instead of failing fast.

## What changed

The three required import credentials are now read with an empty default and
the step aborts with a repo-standard workflow error before deploying anything
when any of them is empty:

```python
db_user = os.environ.get('DST_DB_USER', '')
db_pass = os.environ.get('DST_DB_PASS', '')
token   = os.environ.get('DB_SCRIPT_TOKEN', '')

missing = [name for name, value in (
    ('TORONTOEVENT_DB_USER', db_user),
    ('TORONTOEVENT_DB_PASS', db_pass),
    ('DB_SCRIPT_TOKEN', token),
) if not value]
if missing:
    print("::error::Missing required import credential(s) for the torontoevent.net mirror: " + ", ".join(missing) + ". Nothing was deployed or exported. Set the secret(s) and re-dispatch db-sync-to-mirror.")
    sys.exit(1)
```

Only the secret **names** are printed, never their values, matching the
masking already used in the file. When all three are present, the runner is
built exactly as before (same placeholder substitution, same `/tmp` output).

This does **not** fix the provisioning blocker in #2214 — that remains an
owner/host action (create the `od9pbhr321dt_<db>` MySQL users on the mirror and
re-store the two secrets). This change only stops the workflow from burning a
full run on a credential it already knows cannot log in.

## How it was verified

- `tests/test_db_sync_import_failfast.py` (6 tests): asserts the `admin`
  fallback is gone, the abort names all three required secrets, each missing
  secret exits 1 with its name, and a full credential set builds the runner
  unchanged. `python -m pytest tests/test_db_sync_import_failfast.py -v` → 6 passed.
- The `workflow-lint` (actionlint 1.7.7) gate runs on this PR because it
  touches `.github/workflows/**`.
