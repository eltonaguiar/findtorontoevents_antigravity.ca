# The forward-ingest read endpoint no longer carries the MySQL password

## What was broken

`https://findtorontoevents.ca/_fwd_read_tmp.php` (mirrored to `/tdotevent.ca`)
is the read endpoint `forward-observations-ingest.yml` deploys on every run from
`scripts/db_read_runner.php`. The deploy step injected the secret into the body:

```python
out = (src.replace('FORWARD_READ_TOKEN_PLACEHOLDER', os.environ['DB_SCRIPT_TOKEN'])
          .replace("$db_pass = ''; // FORWARD_DB_PASS",
                   "$db_pass = '" + os.environ['DB_PASS_STOCKS'].replace("'", "\\'") + "';"))
```

So the live file in the docroot contained the `ejaguiar1_stocks` password in
cleartext: 15,329 bytes served by a plain GET, on a host whose docroot is also
reachable over FTP and included in any backup. The committed source was clean
(`$db_pass = ''; // FORWARD_DB_PASS`), which is why every existing guard — all of
them scan git — stayed green. The secret only ever existed in the uploaded copy.

## Why the obvious fix does not work here

Keeping the credential **above** the docroot is the standard answer and it is
impossible on this host. Measured with a throwaway probe on the host itself
(`[self-hosted, gx10]`, run **51669475050**, deleted on exit):

```
php_version=5.2.17   sapi=cgi-fcgi   open_basedir=false   safe_mode=''
script_filename=/home/www/findtorontoevents.ca/_zzops_incl_probe.php
realpath=/home/www/findtorontoevents.ca
php_uid=1001731297 here_owner=1001731297
dir[/home/www]_is_dir=yes perms=40755 owner=0 names=.,..,findtorontoevents.ca
exists[/home/www/.htaccess]=no readable=no
docroot_marker_seen_by_php=yes   root_marker_seen_by_php=no
include_warn=include() [...]: Failed opening '/home/www/_zzops_root_marker.php' for inclusion
php_write_above_docroot=false
php_write_warn=file_put_contents(/home/www/_zzops_phpwrite.txt) [...] failed to open stream: Permission denied
```

`open_basedir` is not the obstacle; permissions and two different filesystem
views are. `/home/www` is root-owned `0755` and holds only this one vhost, so
PHP cannot write there. The FTP login root — which lists `.htaccess`,
`mysqlbackup/`, `sitemap.xml`, `tdotevent.ca/` and every sibling vhost — is a
*separate* view (virtual user `1001731297`), so a file written there is invisible
to PHP. An above-docroot include is unreachable, not merely discouraged.

## What changed

Candidate B: the credential goes in a directory **inside** the docroot that the
server refuses to serve — the pattern this repo already trusts for
`.movies-db-private`, verified live before choosing it:

| URL | answer |
| --- | --- |
| `https://findtorontoevents.ca/.movies-db-private/credentials.php` | **403** |
| `https://findtorontoevents.ca/.movies-db-private/` | **403** |
| `https://tdotevent.ca/.movies-db-private/credentials.php` | **403** |
| `https://findtorontoevents.ca/movies-db-private/credentials.php` | 404 |

- `scripts/db_read_runner.php`: `$db_pass = ''; // FORWARD_DB_PASS` is gone.
  The script `require`s `dirname(__FILE__) . '/.fwd-db-private/credentials.php'`
  and **fails closed**: missing file, unreadable file, non-array return, or an
  empty `pass` all answer `HTTP 500` + `{"error":"credential include ..."}`. No
  passwordless `mysql_connect` fallback — that is exactly the "using password:
  YES against a passwordless grant" accident this endpoint was already fixed for
  once. Everything else in the file (token assert + 403, ping below the connect,
  ops, 404-when-absent) is byte-identical.
- `scripts/.fwd-db-private/.htaccess` (committed): `Deny from all`.
- `.gitignore`: `**/.fwd-db-private/credentials.php` — the credential file is
  written at deploy time and can never be committed.
- `forward-observations-ingest.yml`: only the token is substituted. The password
  goes to `/tmp` as a `return array(...)` file, uploaded **before** the runner in
  the same lftp session (`mkdir -p .fwd-db-private`, `.htaccess`, then
  `credentials.php`, then `_fwd_read_tmp.php`), so the endpoint is never live
  without its credential. The step then asserts the directory answers 403 on the
  live domain and fails the deploy on a `200`. The POST ping gate still runs, and
  it is a real one: the ping is answered *below* `mysql_connect`.
- `mirror-site.yml`: `.fwd-db-private/` excluded from all three mirror passes, so
  the `.ca` → `/tdotevent.ca` copy does not carry a stale credential over the
  private one (or a stray copy into the mirror).

PHP 5.2 constraints held: `dirname(__FILE__)`, no `__DIR__`, no `[]` literals,
no `?:`, no `??`. `tools/php52_lint.py scripts/db_read_runner.php` → 0 findings.

## The regression test

`tests/test_served_php_no_db_password.py` (9 tests) exists because the leak was
invisible to every git-based secret scan: the password was in the **uploaded**
copy, and the uploaded copy is never committed. Three layers:

1. **Committed sources** — no runner may take a password from a deploy-time
   placeholder. Tolerated placeholders are read out of the pipelines in
   `TOLERATED_PIPELINES`, so migrating a pipeline means deleting one entry; a
   stale entry fails its own test (`test_tolerated_pipelines_are_still_offenders`).
2. **Deploy-time substitution** — every `python3 - <<'PY'` block that writes a
   `.php` file is parsed as Python and taint-checked: does the value written to
   *this* file trace back to a password secret? A block that builds two files (a
   served body and a private credential) is judged per file, not as a whole. A
   file uploaded into a dot-directory that ships its own `Deny from all`
   `.htaccess` in the same workflow is exempt; anything else is red.
3. **Runtime** — under `php -S` with `mysql_*` stubbed via `auto_prepend_file`
   (PHP 8 removed the extension): credential present → 200 + `status: ok` and the
   password never echoed; credential absent → 500 `credential include missing`;
   empty password → 500 `credential include empty`; bad token still 403. Runtime
   cases skip when no `php` is on PATH (Windows dev boxes), so CI's Ubuntu job is
   where they run.

Before/after on the same test file:

- `origin/main` (3 failures): `db_read_runner.php` "leaves $db_pass empty under
  FORWARD_DB_PASS for a workflow to overwrite", "still exposes a deploy-time
  password placeholder", and no `.fwd-db-private/credentials.php` ignore entry.
- branch: **9 passed** (`wsl -e python3 -m pytest`, PHP 8.3.6), **5 passed / 4
  skipped** on Windows (no `php`).

## What is still exposed (named, not fixed here)

`TOLERATED_PIPELINES` lists the three pipelines that still substitute a password
into PHP they upload, each with the reason it is a separate migration:

- `db-sync-bidirectional.yml` — 9 `scripts/sync/*.php` scripts to the same host,
  with `DB_PASS_PLACEHOLDER` and a credential map.
- `db-sync-to-mirror.yml` — `db_import_runner.php` to GoDaddy
  (`torontoevent.net`) and `db_export_runner.php` with a per-DB credential map.
- `torontoevent-deploy-live-monitor.yml` — `db_config.php` and the `*_50webs.php`
  helpers.

They are allowlisted by pipeline with that reason, not silent: removing an entry
is what marks a migration done, and the test is red on any *new* placeholder.

## Residual

The live `_fwd_read_tmp.php` still contains the password until the next scheduled
`forward-observations-ingest` run (`cron '41 */6 * * *'`) redeploys it through the
new step. No credential was rotated and no live file was deleted by this change.

## How it was verified

- `wsl -e python3 -m pytest tests/test_served_php_no_db_password.py -q` → 9 passed
- `python -m pytest tests/test_served_php_no_db_password.py -q` → 5 passed, 4 skipped
- same test against `origin/main`'s `scripts/` + workflows → 3 failed, 2 passed, 4 skipped
- `python tools/php52_lint.py scripts/db_read_runner.php` → 0 findings
- `python -m pytest tests/test_php52_lint.py -q` → 9 passed
- `wsl -e php -l scripts/db_read_runner.php` → No syntax errors
- live 403 matrix on `.movies-db-private` (table above), measured on both served domains
