# 2026-12-24 — `/fc/api/` deploy lists never shipped the sync files; adding a fold probe

Two separate defects, both about **what a workflow deploys** rather than what the code does.

## 1. `deploy-fc-api-hotfix.yml` could not repair `/fc/api/`

`findtorontoevents.ca/fc/api/` is the path the live frontend calls. The hotfix workflow
uploads to `/fc/api/`, `/favcreators/api/`, `tdotevent.ca/*` and the GoDaddy host — but
`save_creators.php` was in **none** of its lists:

```
$ git grep -n "save_creators" origin/main -- .github/workflows
(no output)
```

`sync_log.php` shipped only to `*/favcreators/api/` and to `tdotevent.ca/fc/api/`; on
`findtorontoevents.ca/fc/api/` it was never uploaded. `db_schema.php` was in no list at all,
even though `save_creators.php` `require_once`s it.

The files exist on the host anyway, so this was a **tracking/recovery gap, not a serving gap**:
a 2026-12-24 probe found `save_creators.php` answering `401 Unauthorized` on both
`findtorontoevents.ca/fc/api/` and `tdotevent.ca/fc/api/` (i.e. PHP executing, auth refusing),
`session_auth.php` 200, `get_creators.php` 200, `sync_log.php` 200/0 bytes on all four
`{findtorontoevents.ca,tdotevent.ca} × {/fc/api/,/favcreators/api/}` URLs. `torontoevent.net`
timed out at 20 s rather than 404ing (GoDaddy flakiness). The docroot had drifted ahead of the
workflow, which is exactly the state where a redeploy cannot fix a bad file.

`deploy-fc-frontend.yml` explains how that drift survives review: its `paths` list carries
`- '!favcreators/docs/api/**'`, so an API change never triggers a frontend deploy, and the two
Python walkers in it skip anything with `/api/` in the path.

### Change

`deploy-fc-api-hotfix.yml`, all four lists, dependency closure of `save_creators.php` —
`save_creators.php` requires `session_auth.php`, `db_connect.php`, `ensure_tables.php`,
`db_schema.php` and `sync_log.php`; `db_connect.php` requires `db_config.php`:

| list | added |
|---|---|
| 50webs `findtorontoevents.ca/fc/api/` | `save_creators.php`, `sync_log.php`, `session_auth.php`, `ensure_tables.php`, `db_schema.php` |
| 50webs `tdotevent.ca/fc/api/` | same five, from `favcreators/docs/api/` |
| GoDaddy `fc/api/` + `favcreators/api/` | same five |
| Verify step | `save_creators.php` + `sync_log.php` on `.ca` `/fc/api/`, `/favcreators/api/`, `torontoevent.net`, `tdotevent.ca` |

`.htaccess`, `.env*`, `db_config.php`, `db_connect.php`, `config.php` were already present for
`tdotevent.ca/fc/api/`; the added `tdotevent.ca/fc/api/` block previously did not exist at all.
Duplicates were checked after the edit — 0 duplicate remote targets in each list, and every
local source path exists except `.env*`, which are generated earlier in the same job.

GoDaddy is included even though its FTP connect timed out (`connect attempt 1/3 … timed out`
×3, run `51656484521`). The list is correct regardless of today's reachability, and a skipped
`STOR` cannot corrupt anything; if the host stays unreachable the step fails as it already did.

## 2. Nothing could prove the `sync_changelog` fold runs in production

Counting pending rows from outside cannot answer it. `save_creators.php` now short-circuits a
list that only differs in volatile fields (`UNCHANGED (only live status differs)`), one layer
above `sync_log_write()`, so "no new row" is the same observation for *folded* and *no save*.

`scripts/sync/db_diag_fold_probe.php` (token-gated, deployed to `_sync_tmp/` by the existing
`scripts/sync/*.php` glob) calls the **deployed** `sync_log_write()` three times with three
different bodies for one synthetic row key, then reports:

- `require_path` / `require_md5` / `require_bytes` of the `sync_log.php` it actually loaded,
  plus `require_has_fold_marker` and `save_creators_has_unchanged` — so "the fold works"
  cannot be confused with "the host runs an older file";
- per save: `rows_before/after`, `distinct_ids`, `changelog_sync_version_after`,
  `changed_at_after`, `queued_body_rev_after` (which revision the pending row actually carries);
- `final_state`, `verdict`, `cleaned_up`.

`scripts/sync/fold_probe_verdict.php` holds the decision rule alone — no DB, no HTTP — so the
rule can be tested without a host; a wrong rule would otherwise fail identically to a broken
fold. `tests/test_fold_probe_verdict.py` (7 tests, driving the real PHP through a temp driver)
pins: three appended rows → not folded; one row whose queued body is still `rev1` → folded but
`body_matches_latest_revision` false; a fold that keeps the original `changed_at`; a lower
version winning; an incomplete run.

Safety: the probe refuses a synthetic id held by a real account *before* it cleans anything,
and every delete is scoped to rows containing its own `probe-creator-` marker. All PHP is
5.2-safe (`array()`, no closures, no `?:`/`??`), because both files execute on the
**PHP 5.2.17** host, not on the CI runner's 8.3.

`tools/php52_compat_lint.py` now scans `scripts/sync/` for the same reason `live-monitor/api`
was added before it: those files are uploaded to and executed on the 5.2 host, and two of them
had shipped unscanned. Repo-wide run: 150 files, 0 findings, 0 baselined.

Note it is a fix to the **existing** lint, not a second one: `tools/validate_php52.py` already
existed for a narrower check (`php52-gate.yml` scans `investments`); that gap is untouched here
because it is a different scope, not a duplicate path. What was missing was this tree in
`DEFAULT_ROOTS` — and, as the correction below records, in the workflow's `paths`.

`db-sync-bidirectional.yml` gains the step immediately after the read-only diagnostic. Failure
policy is deliberate: **unreachable = unknown** (a warning — `.ca` answers 500 whenever a mirror
export is running), while a served file without the fold marker, or three surviving rows, fails
the job.

## Verification run

```
php -l scripts/sync/db_diag_fold_probe.php          No syntax errors (PHP 8.3.6)
php -l scripts/sync/fold_probe_verdict.php          No syntax errors
php -l favcreators/docs/api/sync_log.php            No syntax errors
python3 -m pytest tests/test_fold_probe_verdict.py \
        tests/test_sync_changelog_coalesce.py \
        tests/test_php52_compat_lint.py -q          38 passed
python -m tools.php52_compat_lint                   150 files, 0 findings
yaml.safe_load both workflows                       OK, 12 / 5 steps
python compile of the probe heredoc                 101 lines, compiles
```

The fold probe's verdict on the live hosts is recorded in the follow-up run linked from the PR;
it is production evidence, not a local claim, so it is not restated here.

## Why the `.ca` 500s are not part of this

`.github/workflows/db-sync-to-mirror.yml` (~L500-534) records the measurement: run
`51650070462`, `.ca` answered 500 to every PHP request from 19:11:41 to 19:18:16 while static
files served 200 and `tdotevent.ca` — same server, account, database — served 200 with no
export running; it recovered at 19:18:47, 31 s after the export step ended, and failed again at
19:21:06. That is export starvation (`mod_fcgid: error reading data from FastCGI server`), not
a deploy fault, and no code change in this PR addresses it.

## Production verdict (run `51661828054`, step 8)

The probe was run from `.github/workflows/db-sync-bidirectional.yml` at
`e577c0ca4419` with `dry_run=false`; the run concluded SUCCESS, which means the step
raised neither "no fold marker" nor "three rows survived".

Deployed file on both hosts is `md5 b2f60b521620676762febe8043b43482`, 7196 B,
byte-identical to the repo blob at `HEAD:favcreators/docs/api/sync_log.php`, with the
fold marker present and `save_creators.php` carrying the `UNCHANGED` short-circuit:

```
findtorontoevents.ca serves /home/www/findtorontoevents.ca/fc/api/sync_log.php
***                  serves /home/od9pbhr321dt/public_html/fc/api/sync_log.php
```

Three saves of one row key, three different bodies:

| host | rows after each save | distinct ids | versions | queued body | `changed_at` | `fold_ok` |
|---|---|---|---|---|---|---|
| `findtorontoevents.ca` | 0→1→1→1 | `[1506]` | 1→2→3 | rev1, rev2, rev3 | 20:31:28, :29, :30 | true |
| `torontoevent.net` | 0→1→1→1 | `[1460]` | 1→2→3 | rev1, rev2, rev3 | 20:31:32, :33, :34 | true |

`body_matches_latest_revision=true`, `changed_at_advanced=true`, `cleaned_up.rows=0` on
both. The `queued body` column is the decisive one: the pending row was rewritten with
rev1, then rev2, then rev3, so the fold republishes the newest list rather than merely
bumping a version counter. Bodies were 70 813 B each, so pre-fix this was 3 rows and
~212 KB.

Corroboration on real traffic in the same run: `findtorontoevents.ca` user 2 went
`row_sv=901 pending=0` (20:10:59Z) → `row_sv=903 pending=1` (20:31:27Z) — two version
increments, one pending row.

The same run drained the queue: `Exported: 3 entries`, `Applied: 3, Skipped: 0,
Conflicts: 0, Errors: 0`, `Marked 3 entries as synced`, then a follow-up export
returned 0 entries. The earlier 55-row whole-DB backlog is empty.

The `md5 60ce4eabad45e92ed914a66b68846cc5` quoted for `sync_log.php` earlier in this
repo's notes is the **CRLF checkout** of the same file (7366 B, 170 CRLF pairs); the
blob/LF form — what the servers hold — is `b2f60b5216…`. Not a version drift.

## Correction: a lint root that cannot be triggered is not coverage

(Two commits, so this is not hidden: the root went in first and this trigger fix follows it up.)

Adding `scripts/sync` to `DEFAULT_ROOTS` is only half the fix. `.github/workflows/
php52-compat-lint.yml` `paths` did not list the tree, so an edit to a `scripts/sync/*.php`
file alone would not have started the gate — the new root would be scanned only when some
*other* file in `paths` changed in the same PR. `paths` (both `pull_request` and `push`)
now carries `scripts/sync/**/*.php`, and the gate's own header comment records why: the
tree deploys to `/findtorontoevents.ca/_sync_tmp` and executes on the 5.2 host.

The same self-describing gap as #2641 (a gate whose own file could not retrigger it), one
level down: a root whose own files could not retrigger the scan.

## Merge result: #2685 and #2697 added the same five files twice

#2685 (`deploy(fc-api): upload sync_log.php to /fc/api/…`) landed first and added the same
dependency closure this PR added — the same five `(local, remote)` tuples, in the same three
lists. Each PR was correct alone; merged into `dbca65fc97d9`, `deploy-fc-api-hotfix.yml`
carried **15 duplicate tuples** (five per list × three lists) and uploaded every one of those
files twice per run. GoDaddy's duplicate was worse: one entry shipped `fc/api/*` twice around
the `favcreators/api/*` half of the list.

Fixed by keeping #2685's blocks (they landed first, they document the closure, and their
comments explain the `/fc/api/` path rather than this probe) and deleting this PR's three
duplicate blocks. Each list keeps exactly one tuple per file.

Guard added: `tests/test_deploy_fc_api_lists_unique.py` (5 tests, stdlib, no network) parses
the workflow's tuple lists and fails on

- the same `(local, remote)` pair appearing twice — the merged-main defect, proven red on
  `dbca65fc97d9` before the fix;
- one remote path fed by two different local sources (upload-order coin flip);
- `sync_log.php` or `save_creators.php` missing from any `/fc/api/` target — the fold is only
  live if the folded `sync_log.php` is the copy `save_creators.php` includes.

Verified after the edit: 5 tests pass, 130 tuples, 0 duplicates, YAML loads, and all five
closure files are present in all three `/fc/api/` lists.

**Worktree hazard noticed while doing this:** another session is editing
`.github/workflows/db-sync-to-mirror.yml` in the *same* checkout (`C:/Users/zerou/tmp/h66-deploy`).
That edit reverted this one mid-flight once. Commits here therefore touch only the two files
this fix owns — never `git add -A`, and never a stash pop in this directory.
