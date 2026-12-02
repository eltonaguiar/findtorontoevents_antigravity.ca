# I reverted main's db-sync fixes with a stale working tree; restoring them

**Date:** 2026-12-02
**Files:** `.github/workflows/db-sync-to-mirror.yml`, `scripts/db_import_runner.php`
**Caused by:** my own PR #1291 (merge `af6d543a4a6f`)
**Repair:** this change

## What I broke

I built the PR in a throwaway worktree based on `origin/main`, but copied the two files in
from the *main working tree*, which was checked out on an old branch
(`fix/resolver-terminal-tags-persist`). Those working-tree copies were behind `main`, so the
commit carried older content as well as my new preflight:

| line | main had (correct) | my commit shipped (older) |
|---|---|---|
| PHP `$db_host` | `'localhost'` (grants are keyed to Host='localhost'; avoids 1044 on 5 of 8 DBs) | `'127.0.0.1'` |
| `EXPORT_SCRIPT_PATH` | `db_export_tmp.php` (the only servable name; `_db_export_tmp.php` 404s) | `_db_export_tmp.php` |
| source-host FTP | `FTP_USERNAME_50WEBS` / `FTP_PASSWORD_50WEBS` | `FTPGODADDYUSER` / `FTPGODADDYPASS` |

The next dispatched run (46796945037) failed in 9 seconds at the very first step:

```
cd: Login failed: 530 Login authentication failed
put: /tmp/export_runner.php: Login failed: 530 Login authentication failed
```

That was me, not the 50webs host: the wrong credential name was being used for the
findtorontoevents.ca FTP. The preflight step I added was skipped, because the job now dies
two steps earlier than the blocker it was written for.

## Repair

Both files are restored to the `af6d543a4a6f^` (pre-merge) content, then only my two
additive changes are re-applied on top:

1. the `?db=__diag__&dbs=a,b,c` write-permission probe in `db_import_runner.php`
2. the "Preflight import permissions on torontoevent.net" workflow step

Verified after the repair: `$db_host = 'localhost'`; `EXPORT_SCRIPT_PATH: db_export_tmp.php`;
source FTP `FTP_USERNAME_50WEBS`/`FTP_PASSWORD_50WEBS`; destination FTP still the GoDaddy
secrets; `php -l` clean; YAML parses; step order deploy → preflight → verify; probe block
present (CREATE + DROP); and the net diff against `origin/main` deletes only my revert
artifacts.

## Lesson

A worktree based on `origin/main` does not protect you from stale *content* if a single file
is copied in from somewhere else. Either edit in the worktree, or `git show origin/main:<path>`
as the base. Check the net diff for deletions before committing: a PR that should only add
a step must not delete lines.
