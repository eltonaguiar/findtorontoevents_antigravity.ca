# `tdotevent.ca/_fwd_read_tmp.php` lived on after the workflow that wrote it

`GET https://tdotevent.ca/_fwd_read_tmp.php` answered `403 {"error":"Forbidden"}` on
2026-12-24 — the file exists and is token-gated — while no workflow in the repo ever
uploads that name to `/tdotevent.ca`. The one workflow that uploads it,
`forward-observations-ingest.yml`, `cd`s into `/findtorontoevents.ca` first.

## Where the second copy came from

`mirror-site.yml` mirrors the entire `.ca` tree into `/tdotevent.ca` on the same 50webs
FTP account, every six hours (`cron: '22 */6 * * *'`, `mirror --reverse /tmp/site_mirror/
/tdotevent.ca/`). Any leftover in `/findtorontoevents.ca` is therefore copied into a
second served docroot on the next mirror, and nothing in the repo then updates or removes
the copy. `git grep` finds no writer for `/tdotevent.ca/...fwd`; `tools/deploy_to_altsite.py`
exists but no workflow invokes it.

The 403 is the file, not a WAF rule: `tdotevent.ca/db_export_tmp.php` and
`tdotevent.ca/no-such-file-xyz.php` both return the same 200-byte Apache 404 body, so the
403 body identifies the script itself.

| request | status | body |
|---|---|---|
| `tdotevent.ca/_fwd_read_tmp.php` | 403 | 21 B `{"error":"Forbidden"}` |
| `tdotevent.ca/fc/api/db_test.php` | 200 | 26 B `{"ok":true,"php":"5.2.17"}` |
| `tdotevent.ca/db_export_tmp.php` | 404 | 200 B Apache 404 page |
| `tdotevent.ca/no-such-file-xyz.php` | 404 | same 200 B body |

## Why one `rm` was not a fix

The same laundering applies to every temp PHP name the repo has ever uploaded: the export
runner, the FTP probe stubs, the forward-reader. Sweeping only `db_export_tmp.php` from the
second docroot would have missed `_fwd_read_tmp.php` entirely, and the next probe workflow
would have added another name the cleanup did not know about.

## What changed

- `db-sync-to-mirror.yml`: new `TRANSIENT_RUNNER_NAMES` env list covering every temp PHP
  name uploaded into a served docroot (`_probe.php _dbprobe.php _db_export_tmp.php
  _export_tmp.php _fwd_read_tmp.php`). The `always()` cleanup now loops over **both**
  served docroots and, for each name, uploads the 404 stub before `rm -f`. Stub-then-remove
  means a refused `rm` still leaves an unservable name, and a 404 cannot be mistaken for a
  working runner the way a leftover `echo "ok"` could.
- `mirror-site.yml`: `--exclude-glob` for all six names on **both** the download into
  `/tmp/site_mirror` and the upload into `/tdotevent.ca`, so a leftover cannot be
  laundered across docroots in the first place.
- `tests/test_transient_runner_exclusion.py`: parses every workflow's lftp heredocs,
  tracks which docroot each `put` lands in (resolving `-o $ENV_VAR` through the workflow's
  own env block), and fails when a served PHP upload is not in the sweep list, when the
  cleanup stops covering both docroots, or when the mirror drops an exclude. Each failure
  mode was mutation-tested.

## Limits

`always()` does not survive a cancelled run, so the sweep only bounds the window for runs
that reach cleanup. The window for a cancelled run stays unbounded until the mirror excludes
land — which is why the excludes matter more than the sweep.
