# torontoevent.net /fc/api/ft_test_db.php 500 (empty body): unsupported collation in ensure_tables.php on MariaDB (Home-148)

## What was broken

`Deploy FC API Hotfix (3 domains)` failed at `Verify endpoints` on `torontoevent.net`
(GoDaddy) in every run since the `ft_test_db.php` probe was added (run 51720931836 and the
earlier failures 51683249846, 51679566026, 51678086309, 51676309134, 51675674245,
51672088062, 51665480106, 51663236446, 51662242265, 51660081900, 51659676813):

```
##[error]torontoevent.net/fc/api ft_test_db.php answered HTTP 500 (''); the FriendTracker endpoints are not deployed here
##[error]torontoevent.net/favcreators/api ft_test_db.php answered HTTP 500 (''); the FriendTracker endpoints are not deployed here
```

The files were deployed (the GoDaddy step uploaded both copies) and the tables existed.
The failure is in `favcreators/docs/api/ensure_tables.php:42,50,61,70,96,110,128`:

```
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
```

`utf8mb4_0900_ai_ci` is a MySQL 8 collation. The GoDaddy host is **MariaDB 10.11.20**,
which rejects it with `Unknown collation: 'utf8mb4_0900_ai_ci'` even for
`CREATE TABLE IF NOT EXISTS` on tables that already exist. `ft_test_db.php` includes
`ensure_tables.php` before anything else, and on PHP 8.3 (GoDaddy: 8.3.38) `mysqli`
defaults to `MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT`, so the rejected DDL throws
`mysqli_sql_exception`. `error_reporting(0)` is set in `ft_test_db.php` / `db_connect.php`,
so the uncaught exception is an HTTP 500 with an empty body.

## Evidence (from a temporary probe workflow on a throwaway branch, deleted after)

PHP 8.3.38 / MariaDB 10.11.20 on torontoevent.net, `/fc/api`:

```
default mysqli_report probe: mysqli_sql_exception: Table 'ejaguiar1_favcreators.zz_no_such_table_7f3a' doesn't exist
collation utf8mb4_0900_ai_ci: mysqli_sql_exception: Unknown collation: 'utf8mb4_0900_ai_ci'
collation utf8mb4_unicode_ci: OK
ensure_tables include: mysqli_sql_exception: Unknown collation: 'utf8mb4_0900_ai_ci' at ensure_tables.php:43
after_ensure table creators=yes ... friendt_events=yes
johndoe rows: 1
ft_test_db include/run: OK body={"database":"connected","tables":{"friendt_friends":true,"friendt_hangouts":true,"friendt_events":true,"users":true},...}
```

A copy of `db_config.php`, `db_connect.php`, `ensure_tables.php`, `ft_test_db.php`,
`initial_creators.json` and the generated `.env` uploaded to
`/fc/api/zz_h148_probe_7f3a/` with the fixed files answered:

```
== temp fixed ft_test_db.php
HTTP 200 bytes 412
== real fc/api/ft_test_db.php (unmodified production)
HTTP 500 bytes 0
== real favcreators/api/ft_test_db.php (unmodified production)
HTTP 500 bytes 0
```

The temporary directory was removed over FTP right after; a follow-up probe confirmed the
temp URL now falls through to the SPA (same as a random nonexistent URL).

## What changed

- `favcreators/docs/api/ensure_tables.php` — all 7 `CREATE TABLE` statements now use
  `COLLATE=utf8mb4_unicode_ci` (works on MariaDB 10.11 and MySQL 8; verified on the host).
  The tables already exist on every host, so this only changes what a fresh install creates.
- `favcreators/docs/api/db_connect.php` — `if (function_exists('mysqli_report') && defined('MYSQLI_REPORT_OFF')) { mysqli_report(MYSQLI_REPORT_OFF); }`,
  matching `db_test.php:8` and `diag_list_state.php:82`. Restores the pre-PHP-8.1 contract that the
  API code is written against (`$conn->query()` returns `false` instead of throwing); without
  it any query error on PHP 8.3 is an empty 500. The guard keeps `db_connect.php` loadable
  where the mysqli extension is absent (e.g. `tests/test_fc_admin_bootstrap_env.py` runs the
  real `login.php` under `php -n` with a mysqli stub that does not define the constant).
- `tests/test_fc_admin_bootstrap_env.py` — `MYSQLI_STUB` now defines `MYSQLI_REPORT_OFF` and
  `function mysqli_report($flags) { return true; }`, since the stub shadows the extension.
- `tests/test_fc_api_include_scope.py` — two new tests:
  `test_ensure_tables_sql_is_mariadb_compatible` (no `utf8mb4_0900_ai_ci`,
  `COLLATE=utf8mb4_unicode_ci` present) and `test_db_connect_disables_mysqli_exceptions`
  (`mysqli_report(MYSQLI_REPORT_OFF);` in code). Both fail on `origin/main` and pass here.

No workflow/deploy-list change was needed: `ensure_tables.php` and `db_connect.php` are
already uploaded to all six served dirs by `deploy-fc-api-hotfix.yml`.

## Verification

- `actionlint -shellcheck= .github/workflows/deploy-fc-api-hotfix.yml` → rc 0
- `python -m pytest -q tests/test_fc_api_include_scope.py tests/test_deploy_covers_fixed_endpoints.py tests/test_deploy_fc_api_lists_unique.py tests/test_diag_endpoints_gated.py tests/test_fc_admin_bootstrap_env.py tests/test_sync_changelog_coalesce.py tests/test_2330_files_only_deploy.py` → 38 passed, 13 skipped (Windows Python without PHP CLI on PATH; the skipped ones need PHP)
- `wsl -e php -l` on `ensure_tables.php`, `db_connect.php`, `ft_test_db.php` → no syntax errors
- `wsl` PHP 8.3.6: `PHP_BINARY=/usr/bin/php python3 -m pytest -q tests/test_fc_admin_bootstrap_env.py` → before the stub fix, 5 failed / 1 passed (`login.php answered HTTP 500`); after, 6 passed
- `PHP_BINARY=/usr/bin/php python3 -m pytest -q tests/test_fc_api_include_scope.py tests/test_deploy_covers_fixed_endpoints.py tests/test_deploy_fc_api_lists_unique.py tests/test_diag_endpoints_gated.py tests/test_fc_admin_bootstrap_env.py` → 31 passed
- Against the pre-fix files (`origin/main`), `tests/test_fc_api_include_scope.py` → 2 failed, 6 passed, naming both new invariants
- Hosted-runner probe on torontoevent.net: fixed copy → HTTP 200 / 412 B / `database="connected"`; production copy → HTTP 500 / 0 B
