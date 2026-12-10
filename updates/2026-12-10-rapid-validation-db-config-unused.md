# The .net DB config was never used: `db_config.php` was uploaded but nothing included it

**Date:** 2026-12-10

## What was broken

`.github/workflows/torontoevent-rapid-validation.yml` has a step *Write torontoevent.net DB config for rapid_validation* that
generates `rapid_validation/api/db_config.php`:

```php
define('DB_HOST', 'localhost');        // GoDaddy, not the shared host
define('DB_NAME', 'ejaiaguiar1_stocks');
```

with the user/password inlined from `TORONTOEVENT_DB_USER` / `TORONTOEVENT_DB_PASS`. The deploy step then uploads every
`rapid_validation/api/*.php` over FTP, **including that file**.

Neither `rapid_signal_engine.php` nor `run_validation.php` ever referenced `db_config.php`. Both hardcoded:

```php
$DB_HOST = 'mysql.50webs.com';
```

So on torontoevent.net the engine has been connecting — when it can connect at all — to the *other* host's database with the
*other* credentials, while a file containing the correct GoDaddy values sat next to it, unused. The step looked like
configuration and had no effect: a silent no-op of exactly the class this audit exists to find.

## What changed

Both endpoints now prefer the deployment-specific config when it exists:

```php
if (file_exists(__DIR__ . '/db_config.php')) {
    require_once __DIR__ . '/db_config.php';
}
...
$DB_HOST = defined('DB_HOST') ? DB_HOST : 'mysql.50webs.com';
$DB_USER = defined('DB_USER') ? DB_USER : '...';
$DB_PASS = defined('DB_PASS') ? DB_PASS : '...';
$DB_NAME = defined('DB_NAME') ? DB_NAME : 'ejaguiar1_stocks';
```

Local defaults are unchanged, so the `findtorontoevents.ca` deployment (which has no `db_config.php`) behaves exactly as before.

## Verification

- `php -l` clean on both files.
- Executed `?action=status` under PHP 8.3.37 **with** and **without** a `db_config.php` present: both still emit parseable
  JSON (`{"ok":false,"error":"mysqli extension unavailable on this host","db":"unavailable"}`), i.e. the new include does not
  introduce a fatal or change the failure mode.
- Resolution order checked directly: with `DB_HOST` defined the constant wins (`from-config`), otherwise the local default
  is used — the branch that `findtorontoevents.ca` takes.

## Does not fix the red

This endpoint still cannot answer without the `mysqli` extension on the host (#2004). It removes a silent no-op and makes the
.net deployment actually use its own database, which is a prerequisite for ever getting it green.
