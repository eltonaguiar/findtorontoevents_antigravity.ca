# rapid_validation engine: run on PHP 5.2 (no mysqli) and on PHP 8 (no fatal on a failed query)

**Date:** 2026-12-10 — makes the deployed fix permanent in the repo.

## Why the engine needs to be 5.2-safe

`findtorontoevents.ca` and `tdotevent.ca` both run **PHP 5.2.17**, and `tdotevent.ca`'s build has **no mysqli extension**. The engine's guard

```php
if (!function_exists('mysqli_connect')) { ... db => 'unavailable' ... }
```

therefore reported `db:"unavailable"` for a host that reaches the database perfectly well over `ext/mysql`. It also had **no `db_config.php`** at
all, so it fell back to the engine's defaults.

## What this adds

1. A `mysqli_*` → `mysql_*` shim, defined only when the real functions are missing. Nothing changes on hosts that have mysqli.
2. `mysqli_report(MYSQLI_REPORT_OFF)` guarded by `function_exists`, because `mysqli_report` does not exist in PHP 5.2 — an unguarded call would
   fatal on exactly the two hosts this change is for.

## Verified live on all three hosts (same database, same answer)

```
torontoevent.net      PHP 8.3.37  {"ok":true,"db":"connected","rankings":{"promoted":13,"testing":36,"eliminated":22},
                                  "signals":{"total":35426,"closed":35426},"last_updated":"2026-12-10 14:22:06"}
findtorontoevents.ca  PHP 5.2.17  identical
tdotevent.ca          PHP 5.2.17  identical   (was: {"ok":false,"db":"unavailable","signals":{"total":0}})
```

`tdotevent.ca` also received a `db_config.php` pointing at `mysql.50webs.com` / `ejaguiar1_stocks`; its previous state had none, so the engine
used its built-in fallbacks. Originals on both hosts were renamed to `rapid_signal_engine.php.bak-20261210T1426Z` before the upload.

`php -l` clean. The shim is a compatibility path, not a rewrite: the SQL is unchanged, including the backticked `` `rank` `` that the older
`.ca`/`tdotevent` copies lacked (`` rank `` is a reserved word on MySQL 8, which is why those two reported `rankings` as zeros against the same
database that `.net` read as 13/36/22).

## Still true

`torontoevent.net` (GoDaddy) reads `mysql.50webs.com` over the network (239 ms measured on the host). That is a deliberate cross-host
arrangement until the GoDaddy-local MySQL password is available; the site's own `api/.env` is stale (`admin@localhost` → 1045).
