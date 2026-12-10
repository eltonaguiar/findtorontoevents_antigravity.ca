# `db_config.php` was deployed but never loaded: `__DIR__` does not exist on PHP 5.2

**Date:** 2026-12-10

Run 48552002197 (13:03Z) proved the deploy half works:

```
wrote rapid_validation/api/db_config.php
Files deployed
Status: FAILED
Error: Database connection failed
```

So the file with the rotated password *was* uploaded, and the endpoint still fell back to the old literal.

## Cause

#2006 made both endpoints load the file with:

```php
if (file_exists(__DIR__ . '/db_config.php')) { require_once __DIR__ . '/db_config.php'; }
```

`__DIR__` was introduced in **PHP 5.3**. This host behaves like PHP 5.2 — the tell is that `run_validation.php` previously died with
`Call to undefined function http_response_code()`, which is a 5.4 function. On 5.2 the token is not a constant, so the path becomes the
literal string `__DIR__/db_config.php`, `file_exists` is false, and the endpoint quietly uses the hardcoded fallback. A correct deploy that
appears to do nothing.

## Fix

`dirname(__FILE__)`, which is valid in every PHP from 4 onwards:

```php
if (file_exists(dirname(__FILE__) . '/db_config.php')) { require_once dirname(__FILE__) . '/db_config.php'; }
```

Both endpoints changed; no other behaviour touched.

## Verification

- `php -l` clean on both files; `__DIR__` count is now 0 and `dirname(__FILE__)` appears twice per file.
- Behavioural check with a sibling `db_config.php` present: the status endpoint still returns parseable JSON on a host without mysqli,
  i.e. the new include does not introduce a fatal.
- Live confirmation is the next `.ca` dispatch: with the file present **and** the path correct, the endpoint should report `db:"connected"`.
