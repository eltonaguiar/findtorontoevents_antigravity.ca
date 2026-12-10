# .net rapid-validation: repointed at the host that answers, and the mysqli-exception fatal removed

**Date:** 2026-12-10 — root-caused with measurements taken **on the server itself** over FTP. Endpoint verified back up at 14:18Z.

## What was actually wrong (three layers, one of them mine)

| # | Layer | Evidence |
|---|---|---|
| 1 | `DB_HOST` was `localhost`, which this hosting account refuses | on-server probe: `localhost -> 1045 Access denied for user 'ejaguiar1_stocks'@'localhost'`; `mysql.50webs.com -> ok, 35,426 rapid_signals, 239 ms` |
| 2 | The engine assumed queries could fail quietly | live PHP 8.3: `Uncaught mysqli_sql_exception: Table 'ejaguiar1_stocks.rapid_strategy_stats' doesn't exist ...:91` |
| 3 | My earlier fixes moved the wrong field | #2037 pinned host/name but kept the overwritten user; #2045 hardcoded the account with the wrong password |

The credential was never wrong. The 13-char password in the deployed `db_config.php` authenticates against `mysql.50webs.com` from
both this workstation and the GoDaddy host. Only the host was.

## Layer 2 is the interesting one

`rapid_signal_engine.php` wraps its `rapid_strategy_stats` queries in `if ($result)` — written for `mysqli_query` returning `false`.
PHP 8.1 changed the default to `MYSQLI_REPORT_ERROR|STRICT`, so a missing table **throws** and the guards never run: the whole status
response dies as an uncaught fatal (HTTP 500, zero bytes — the same signature I misattributed to "no mysqli" in #2004). One line restores
the intended tolerance:

```php
mysqli_report(MYSQLI_REPORT_OFF);
```

With that, the guards do their job: rankings fall back to zeros, `last_updated` falls back to `MAX(created_at)` from `rapid_signals`, and
the endpoint reports real data instead of dying.

## Changes

- `.github/workflows/torontoevent-rapid-validation.yml`: `DB_HOST` pinned to `mysql.50webs.com` (both the PHP skeleton and the inline
  generator), so a deploy cannot re-point it at `localhost`.
- `rapid_validation/api/rapid_signal_engine.php`: `mysqli_report(MYSQLI_REPORT_OFF);` before the connect, with a comment recording why.
- Repository secrets `TORONTOEVENT_DB_USER` / `_PASS` / `_HOST` / `_NAME` restored to the values that authenticate (they had been
  overwritten at 13:12Z with the ejaguiar1_events account, which broke this endpoint and put six other workflows at risk — issue #2046).

## Verification

Live, after deploying the two files over FTP and deleting the probe:

```
https://torontoevent.net/rapid_validation/api/rapid_signal_engine.php?action=status
{"ok":true,"db":"connected","initialized":true,
 "rankings":{"promoted":0,"testing":0,"eliminated":0},
 "signals":{"total":35426,"closed":35426},
 "last_updated":"2026-11-20 19:49:19","timestamp":"2026-12-10 14:18:32"}
```

`php -l` clean on the engine; workflow YAML parses, one job. The temporary probe file was deleted and now returns HTTP 404.

## Note on the data

This endpoint now serves the `ejaguiar1_stocks` dataset (35,426 signals, last written 2026-11-20), not the older GoDaddy-local set
(12,149, last written 2026-12-10 05:12). No database reachable from this host contains both `rapid_signals` **and** `rapid_strategy_stats`,
so `rankings` reads as zeros until something populates that table. That is a data question for whoever owns the local MySQL account, not
something to paper over in the PHP.
