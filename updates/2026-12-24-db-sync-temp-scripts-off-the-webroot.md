# DB sync: stop deploying PHP into the docroot, and reap what is already there

Card: Home-89. Branch: `fix/db-tmp-script-reaper`.

## What was broken

Three separate defects sat behind one symptom: `https://findtorontoevents.ca/db_export_tmp.php`
answered `403` with a 21-byte `{"error":"Forbidden"}` body to anyone, from anywhere.

1. **The nightly mirror sync exported from the web server.** `db-sync-to-mirror.yml` deployed
   `db_export_runner.php` into both 50webs docroots and drove it over HTTP. The file contained the
   `DB_SCRIPT_TOKEN` guard plus the full 8-database credential map, so the whole map lived in a
   world-readable webroot. The request token travelled in the query string (`?token=`), which lands
   in access and proxy logs.
2. **`scripts/db_import_runner.php` carried its MySQL login inline.** It authenticated with
   `X-Script-Token`, then read `$db_user`/`$db_pass` from constants that the deploy step substituted
   into the file it uploaded to the GoDaddy root. The nonce only hid the login, it did not remove it.
3. **Temp PHP scripts were left behind.** Not because `always()` was skipped — it is not. Measured
   on 2026-12-24: db-sync runs 51532448291, 51105194263, 51656031176 and 51662400648 were each
   cancelled inside "Export databases", and every one still ran its `if: always()` cleanup step to
   `completed/success` (a purpose-built probe force-killed at its own `timeout-minutes` did the
   same). They were left behind because the cleanup step cannot prove it worked: every lftp call in
   it ends in `|| echo` and nothing lists the docroot afterwards. `_fwd_read_tmp.php` is in that
   step's delete list, runs 51656031176 and 51662400648 both reported it `success`, and a listing at
   20:58:47Z still showed the file at its 18:54 mtime. Run 51641287262 also left
   `db_export_tmp.php` in `/findtorontoevents.ca` (19,443 bytes, MDTM `20261224203443`, still listed
   at 20:55:02Z).

## What changed

- **`tools/db_mirror_export.py`** (new) replaces the deployed export runner. It runs on the
  self-hosted runner, connects to `mysql.50webs.com` itself, and writes the same
  `.b64gz` contract the import side already expects (single gzip member, base64 in 3,145,728-byte
  slices, `;\n` statements, `FOREIGN_KEY_CHECKS` 0/1, per-table `DROP` + `SHOW CREATE` + 500-row
  `INSERT`s). Credentials come from `DB_CREDENTIALS_JSON` and never leave the runner process.
  `scripts/db_export_runner.php` is deleted, along with its two test files.
- **`scripts/db_import_runner.php`** takes a per-run nonce in the `X-DB-Nonce` **request header**
  (not the query string) and answers a mismatch with `404 Not Found`, `Content-Length: 0`, and no
  body — a distinguishable error would prove the file exists. The MySQL login now arrives in the
  POST **body** (`user`/`pass`), so the deploy step substitutes only the nonce; it refuses to upload
  if any placeholder survives. PHP 5.2 has no `hash_equals`, so the comparison is a length-checked
  XOR loop.
- **`tools/reap_web_tmp_scripts.py`** (new) sweeps the deployed names from every docroot over FTPS.
  Existence is judged by `LIST` and nothing else: after the sweep it lists the directory again and a
  name that is still there is a finding (`::error`, exit 1). A 120-minute age guard keeps anything
  younger than that, because a deploying run may own it (`db-sync-bidirectional.yml` alone allows
  30 minutes and `db-sync-to-mirror.yml` 90). `_fwd_read_tmp.php` and `_db_read_tmp.php` are
  keep-list: never deleted, reported with their age on every tick. `_sync_tmp/` is swept of `*.php`
  and removed when empty.
- **`.github/workflows/db-sync-tmp-reaper.yml`** (new) runs the reaper every 10 minutes in its own
  literal concurrency group `db-sync-tmp-reaper`, so it cannot be cancelled by a sync. The sync's
  own `always()` cleanup was not enough — not because a cancelled job skips it (it does not), but
  because that step reports success without listing afterwards, so a failed delete is invisible,
  and it cannot run at all if the runner dies mid-job.
- **`db-sync-to-mirror.yml`**: 1,797 → 500 lines. It exports on the runner, deploys the import
  runner with only the nonce substituted, and its cleanup step now covers both 50webs docroots.

### Why LIST and not HTTP

Measured 2026-12-24T20:51:12Z against all three vhosts:

| reading | what it proves |
|---|---|
| `403` + 21 B `{"error":"Forbidden"}` | a PHP file answered — present |
| XML 404 (992 B) or HTML 404 (355 B) | absent |
| `412` + 21 B `denied by modsecurity` | nothing; the edge blocked us before PHP ran |

`tdotevent.ca/zz_probe2.txt` — a name that was never uploaded — answered `412` in the same second
that `tdotevent.ca/_fwd_read_tmp.php` (present, 15,329 B) also answered `412`. All nine names on
`torontoevent.net` answered `000`. There is no HTTP status left that means "absent", so the reaper
contains no HTTP client at all (pinned by a test): one `LIST` per docroot, no WAF involvement.

## Verified

- `python -m pytest tests/test_db_sync_*.py tests/test_db_mirror_export.py tests/test_db_import_runner_nonce.py -q`
  → **78 passed**.
- **Export, on gx10** against the real source: 8 databases in 197 s; `ejaguiar1_stocks.b64gz`
  238,812,444 B → 1,143,750,063 B of SQL; row counts matched after import into a local
  `mysql:8.0`. 20 `stocks` VIEWs are excluded; the two STORED GENERATED columns
  (`stocks.analyst_actions.dedupe_key`, `stocks.picks_now_tracker.pick_date`) are excluded from
  the column list; `bt_backtest_trades` (29.9 GB) and `at_local_picks` (14.5 GB) are skipped by
  the size guard and reported in the status file.
- **Reaper, live over FTPS from gx10**, planted stubs backdated with `SITE UTIME` so the age guard
  would not shield them:

  ```
  LIST (BEFORE) 2026-12-24T20:59:15Z   /findtorontoevents.ca: 264 entries
      PRESENT db_export_tmp.php     MDTM 20200101000000     19 B   <-- planted stub
      PRESENT _fwd_read_tmp.php     MDTM 20261224185428  15329 B   (keep-list)
                                      /tdotevent.ca: 272 entries
      PRESENT _db_export_tmp.php    MDTM 20200101000000     19 B   <-- planted stub
      PRESENT _fwd_read_tmp.php     MDTM 20261224124412  15329 B   (keep-list)

  reap 2026-12-24T20:59:15Z
    LIST /findtorontoevents.ca -> 264 name(s)
    /findtorontoevents.ca/db_export_tmp.php: REMOVED, 3671819 min old
    LIST /findtorontoevents.ca/_sync_tmp -> 0 name(s)
    LIST /tdotevent.ca -> 272 name(s)
    /tdotevent.ca/_db_export_tmp.php: REMOVED, 3671819 min old
    LIST /tdotevent.ca/_sync_tmp -> 0 name(s)
    keep-list: /findtorontoevents.ca/_fwd_read_tmp.php present, 125 min old
    keep-list: /tdotevent.ca/_fwd_read_tmp.php present, 495 min old
  exit=0

  LIST (AFTER) 2026-12-24T20:59:16Z
      /findtorontoevents.ca: 263 entries   (both stubs absent)
      /tdotevent.ca: 271 entries           (both stubs absent)
      _fwd_read_tmp.php still listed on both, unchanged MDTM and size
  ```

  The first live run (20:57:24Z) removed a real orphan: `/tdotevent.ca/db_export_tmp.php`,
  19 B, backdated to 2020. `/findtorontoevents.ca/db_export_tmp.php` (19,443 B at 20:55:02Z) was
  already gone by the 20:57:12Z listing — between-runs window, which is exactly why a 404 proves
  nothing and the proof is LIST-before/LIST-after around a planted stub.
- **`torontoevent.net` could not be swept or listed**, and this is an environment fact, not a code
  result: ports 21, 990 and 443 to `132.148.176.163` all time out from gx10 and from the Windows
  box from 20:55Z on (`https://tdotevent.ca` still answers 301), while the same egress IP was
  connected to it at 20:47Z. Both boxes share egress `142.126.185.227`, so this is an IP-scoped edge
  block after heavy probing, and the GoDaddy reaper step will report `UNREACHABLE` (exit 1) until it
  clears. The mirror upload in `db-sync-to-mirror.yml` is subject to the same block.

### Not verified

`php -l scripts/db_import_runner.php` was not run: no PHP binary exists on this box (`which php` is
empty). The file is covered by `tests/test_db_import_runner_nonce.py`, which strips comments and
asserts the auth block contains no `echo`, no `403`, no `Forbidden` and no `token`, that the login is
read from the request body, and that the deploy step substitutes only the nonce.

## Owner-only follow-ups

- Rotate `DB_SCRIPT_TOKEN`: it was world-readable in a docroot for as long as the runner was deployed
  there.
- 50webs' own WAF/security-audit alerting on `*_tmp.php` is outside this repo.
- `scripts/db_read_runner.php` still injects `FORWARD_DB_PASS` into a deployed file — same defect
  class, separate fix.
- `ops-ftp-names.yml` / `ops-ftp-php-test.yml` still write unauthenticated stubs under the reaped
  names; they should be retired or token-gated. The reaper covers them either way.
- `_fwd_read_tmp.php` remains deployed on both 50webs hosts by design (15,329 B each); it is reported
  every tick, never deleted.
