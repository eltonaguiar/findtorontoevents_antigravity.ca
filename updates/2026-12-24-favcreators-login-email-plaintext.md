# /fc/api/login rejects real accounts (Home-94)

## What was broken

Two independent defects made `/fc/api/login.php` answer `{"error":"User not found"}` for every
real row in `users`.

1. **Include-scope clobber** — `ensure_tables.php` runs at include scope, so its locals are the
   caller's locals. Its guest-list seed decoded into `$data`; `login.php` had already decoded the
   request body into `$data` before the `require_once`, so `$email` became `''` and the query ran
   `WHERE email = ''`. Fixed on `main` by c3b7c6fc50b5 (PR #2699); verified live on both vhosts.
2. **`login_email.php` matched the password inside SQL** — it ran
   `SELECT … WHERE email = '$email' AND password = '$password_hash'` with `$password_hash = md5($password)`.
   The `users.password` column is mixed: `ft_register.php:32` writes `md5(password)`, while the
   seeded and legacy rows hold the plaintext. The SQL match therefore only ever accepted
   registrations made through `ft_register.php`, and rejected every seeded account that
   `login.php` accepted. This one was still live.

A third, latent defect made defect 2 unfixable in production even after a repo fix:

3. **Neither endpoint was ever uploaded.** `.github/workflows/deploy-fc-api-hotfix.yml` shipped
   `ensure_tables.php`, `save_creators.php`, `sync_log.php`, `db_connect.php`, `config.php` and
   `db_schema.php`, but not `login.php` or `login_email.php`. `deploy-fc-frontend.yml` explicitly
   excludes `favcreators/docs/api/**` and `deploy-friendtracker.yml` globs only `ft_*.php`. The
   copies served by `/fc/api/` arrived through the site-wide mirror, which is why the live
   `ensure_tables.php` was stale (still assigning `$data`) while `main` was already correct.

## What changed

- `favcreators/docs/api/login_email.php` — select the row by email only, then verify in PHP:
  `$password !== $user['password'] && md5($password) !== $user['password']` → `Invalid credentials`.
  Both encodings now work, plaintext and md5. No data migration, no credential rotation.
  No `hash_equals` (PHP 5.6+); the host runs PHP 5.2.17.
- `.github/workflows/deploy-fc-api-hotfix.yml` — `login.php` + `login_email.php` added to all six
  served dirs: `findtorontoevents.ca/fc/api`, `findtorontoevents.ca/favcreators/api`,
  `tdotevent.ca/fc/api`, `tdotevent.ca/favcreators/api`, GoDaddy `fc/api`, GoDaddy `favcreators/api`.
- `tests/test_fc_api_include_scope.py` — two new invariants:
  `test_login_email_verifies_the_secret_in_php` (no password comparison inside the SQL, md5 form
  still accepted) and `test_deploy_workflow_ships_the_login_endpoints` (all twelve remote paths
  present). Both fail against `origin/main`'s blobs and pass on the branch.

## How it was verified

Before (prod, 2026-12-24 20:36–21:0xZ, `findtorontoevents.ca` and `tdotevent.ca`):

```
login.php        johndoe/password123  {"error":"User not found"}
login.php        johndoe/wrong-pass  {"error":"User not found"}      <- identical, so no rows matched
login.php        admin/…             {"user":{…,"role":"admin"}}    <- admin branch is above the include
login_email.php  bob/bob             {"error":"Invalid credentials"} <- after #2699, still broken
```

After #2699 landed and the hotfix re-uploaded `ensure_tables.php`:

```
login.php        johndoe/password123  {"user":{"id":5,…,"display_name":"John Doe"}}
login.php        johndoe/wrong-pass  {"error":"Invalid credentials"}
login_email.php  bob/bob             {"error":"Invalid credentials"} <- this PR
```

Local harness (WSL, PHP 8.3.6, MariaDB 10.11.14, `main`'s `ensure_tables.php`/`login.php` plus the
fixed `login_email.php`, production-shape `user_lists(user_id=0)` row present):

```
bob/bob            login_email -> {"id":1,…,"provider":"email"}     (plaintext row)
bob/wrong          login_email -> {"error":"Invalid credentials"}
md5user/secret123  login_email -> {"id":3,…,"provider":"email"}     (md5 row written like ft_register.php)
md5user/wrong      login_email -> {"error":"Invalid credentials"}
ghost/anything     login_email -> {"error":"Invalid credentials"}
bob/bob            login.php   -> {"user":{"id":1,…}}
md5user/secret123  login.php   -> {"user":{"id":3,…}}
```

`php -l` clean on `login_email.php` (PHP 8.3.6); the workflow parses with `yaml.safe_load`;
`tests/test_fc_api_include_scope.py` 6 passed. No response body contains a password or a 32-hex hash.
