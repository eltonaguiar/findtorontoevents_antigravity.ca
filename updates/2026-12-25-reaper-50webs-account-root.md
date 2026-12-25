# Reaper: sweep the 50webs FTP account root as well as both docroots (Home-118)

Date: 2026-12-25
Card: Home-118 — "Nothing sweeps the 50webs FTP account root"
Files: `.github/workflows/db-sync-tmp-reaper.yml`, `tools/reap_web_tmp_scripts.py`,
`tests/test_db_sync_tmp_reaper.py`

## What was broken

The scheduled temp-PHP reaper swept only `/findtorontoevents.ca` and `/tdotevent.ca` on the
50webs account (`db-sync-tmp-reaper.yml` step "Reap 50webs docroots"). `.` was passed only on
the GoDaddy mirror host. On 50webs the FTP login directory is the **account root** — one level
*above* both served docroots, not the web root (`forward-observations-ingest.yml:126-129` had
to `cd findtorontoevents.ca`, because uploading to the login dir 404s). So any `DEFAULT_NAMES`
file left at the account root could never be swept.

Confirmed read-only against `ftps2.50webs.com` (FTPS) on 2026-12-25:

- `PWD` is `/`; `NLST .` returns 15 entries: `./.`, `./..`, `./.htaccess`,
  `./ZZZ_OLD_OFFLINE_2026-12-24`, `./ejaguiar1.50webs.com`, `./findtorontoevents.ca`,
  `./fixwindows.50webs.org_OFFLINE_2026-12-24`, `./friendpair2.50webs.org_OFFLINE_2026-12-24`,
  `./mysqlbackup`, `./siteaudit-report-20261224-185006.html`, `./siteaudit-report-20261224-185006.json`,
  `./sitemap.xml`, `./surftorontoevents.50webs.org`, `./tdotevent.ca`,
  `./torontoeventsvamp.50webs.org`.
- `MDTM` on a directory (`findtorontoevents.ca`, `mysqlbackup`) answers
  `550 I can only retrieve regular files`; `MDTM` on a root file (`sitemap.xml`) answers `213`.
- `NLST _sync_tmp` at the root answers `550 Can't check for file existence` (absent).

No temp-PHP names were present at the root in this listing, but the card recorded a transient
`_zzops_root_marker.php` appearing at 2026-12-24T21:23:44Z and vanishing in the next listing,
so the root is written to by probes.

## What changed

1. **`.github/workflows/db-sync-tmp-reaper.yml`** — the 50webs step (renamed
   "Reap 50webs account root and docroots") now runs:
   ```
   python3 tools/reap_web_tmp_scripts.py \
     --dir . \
     --dir /findtorontoevents.ca \
     --dir /tdotevent.ca \
     --min-age-minutes 120
   ```
   Same secrets (`FTP_HOST`, `FTP_USERNAME_50WEBS`, `FTP_PASSWORD_50WEBS`), same `if: always()`,
   no `continue-on-error`, same 120-minute age guard. It uses `.` for the login directory, the
   same spelling the GoDaddy mirror-root step already uses. Verified on the live server that
   `MDTM .htaccess`, `MDTM sitemap.xml` and `NLST .` all work with `.` relative paths.

2. **`tools/reap_web_tmp_scripts.py`** — docstring only: records that a `--dir` may be the FTP
   account root and why that is safe. How `list_names()` / `reap()` handle directories
   (verified in the code):

   - `list_names(".")` returns the basenames of `NLST .`, which are compared against
     `self._candidates()` = `DEFAULT_NAMES` + `KEEP` (`_candidates`, `_sweep_dir`). Only exact
     names match; `findtorontoevents.ca`, `tdotevent.ca`, `mysqlbackup`, `.htaccess`,
     `sitemap.xml`, etc. are never candidates.
   - A matched name is passed to `_delete_unless_young(path)`, which first calls `MDTM`. A
     directory answers 550 (`_ABSENT_CODES`), so `_age()` returns `None` and the path is kept
     (`KEPT, age unknown`), never deleted. Only a regular file with a readable mtime older than
     120 minutes reaches `ftp.delete(path)`.
   - `_reap_subtree(".", "_sync_tmp")` lists `_sync_tmp`; a 550 returns an empty list and the
     method returns before any `rmd`, so a directory named `_sync_tmp` at the root is not removed
     and `_sync_tmp` absence is a no-op. Directories in the root listing are never `rmd`'d.
   - `_verify()` lists `.` again; only names in `self.names` that are not `KEEP` and not
     age-kept count as `still_present`. KEEP names are reported each tick.

3. **`tests/test_db_sync_tmp_reaper.py`** — added a `_AccountRootFTP` stub modelled on the
   measured server behavior (`PWD /`, `NLST .` including docroot directories, `MDTM` on a
   directory → 550 `I can only retrieve regular files`) and four tests:
   - `test_the_account_root_is_swept_by_name_and_directories_are_never_touched` — root-level
     `db_export_tmp.php` and `_probe.php` deleted; `_fwd_read_tmp.php` and `_db_read_tmp.php`
     (KEEP) reported and not deleted; unrelated root names (`siteaudit-report-20261224.html`,
     `sitemap.xml`, `.htaccess`, `another_php_file.php`) untouched; docroot directories
     never deleted.
   - `test_a_young_file_at_the_account_root_is_kept_but_an_old_one_is_swept` — 120-min guard
     applies at the root too.
   - `test_a_directory_at_the_account_root_named_like_a_candidate_is_kept_not_deleted` — even a
     directory named `db_export_tmp.php` is kept (MDTM 550 → age unknown).
   - `test_the_account_root_does_not_try_to_remove_a_missing_subtree` — no `rmd` is attempted
     on root directories.
   - `test_the_50webs_pass_sweeps_the_account_root_too` — the workflow step for
     `FTP_USERNAME_50WEBS` passes `--dir .` plus both docroots, `--min-age-minutes 120`, and no
     `--name`/`--subtree` override.

## Live read-only probe (no writes to the host)

```
NLST . count: 15   (see list above)
MDTM sitemap.xml -> 213 20260205051346
MDTM findtorontoevents.ca -> 550 I can only retrieve regular files
MDTM mysqlbackup -> 550 I can only retrieve regular files
NLST _sync_tmp -> error_perm 550 Can't check for file existence
NLST findtorontoevents.ca -> 264 entries
```

## Verified

- `python -m pytest -q tests/test_db_sync_tmp_reaper.py` → **25 passed** (was 20 passed before
  the new tests), rc=0.
- `actionlint -shellcheck= .github/workflows/db-sync-tmp-reaper.yml` → rc=0, no output.
- `python scripts/lint_workflow_masking.py --fail-on-new` → rc=0 (0 new).
- `python tools/gha_stagger_minute_zero.py --verify` → rc=0 (0 crons at minute 0).
- `python scripts/schedule_guard_lint.py` → rc=0 (0 findings).
- `python -m pytest -q tests/test_workflow_lint_gate.py tests/test_remote_docroot_list.py`
  → 48 passed, rc=0.
- End-to-end offline run of `main()` with `--dir . --dir /findtorontoevents.ca
  --dir /tdotevent.ca --min-age-minutes 120` against a fake FTPS account root: root
  `db_export_tmp.php` and docroot `db_export_tmp.php` removed, root `_fwd_read_tmp.php`
  reported on the keep-list, `.htaccess` and `sitemap.xml` untouched, no `rmd` calls,
  exit 0.
