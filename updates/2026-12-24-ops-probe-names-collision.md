# Ops probes: stop uploading live runner names, and make cleanup run always

**Date:** 2026-12-24
**Card:** Home-107
**Files:** `.github/workflows/ops-ftp-names.yml`, `.github/workflows/ops-ftp-php-test.yml`,
`tests/test_ops_probe_names.py`

## What was broken

Two dispatch-only diagnostics uploaded `<?php echo "ok"; ?>` stubs into `/findtorontoevents.ca`
— the served docroot the db-sync workflows publish real runners to — and deleted them only at
the tail of the same `run:` block:

- `ops-ftp-names.yml` uploaded `_probe.php`, `_dbprobe.php`, `db_export_tmp.php`,
  `_db_export_tmp.php`, `_export_tmp.php`.
- `ops-ftp-php-test.yml` uploaded `_db_export_tmp.php` and `zz_probe2.txt`.

Two consequences:

1. **Name collision with production runners.** `db_export_tmp.php` and `_db_export_tmp.php`
   are the names `db-sync-to-mirror.yml` publishes (`EXPORT_SCRIPT_PATH`, and
   `put ... -o $EXPORT_SCRIPT_PATH`). A stub left behind under either name shadows the real
   export script on the live docroot and answers HTTP 200 `ok` — indistinguishable from a
   healthy runner. `db-sync-bidirectional.yml` mputs `scripts/sync/*.php` into `_sync_tmp/`,
   so those basenames are live names too.
2. **Cleanup was skipped exactly when it was needed.** The `rm -f` ran inline at the end of
   the probe step, with no `if: always()`. Any failure earlier in that step — including the
   `set +e` probe loop it ends with — left the stubs served, with no further cleanup anywhere.

## What changed

Renamed stub names (all now carry the `_opsprobe_` prefix; nothing else writes that prefix):

| Workflow | Was | Now |
|---|---|---|
| `ops-ftp-names.yml` | `_probe.php` | `_opsprobe_probe.php` |
| `ops-ftp-names.yml` | `_dbprobe.php` | `_opsprobe_dbprobe.php` |
| `ops-ftp-names.yml` | `_export_tmp.php` | `_opsprobe_export_tmp.php` |
| `ops-ftp-names.yml` | `db_export_tmp.php` | **dropped** (live runner name, not probed) |
| `ops-ftp-names.yml` | `_db_export_tmp.php` | **dropped** (live runner name, not probed) |
| `ops-ftp-php-test.yml` | `_db_export_tmp.php` | `_opsprobe_export_tmp.php` |
| `ops-ftp-php-test.yml` | `zz_probe2.txt` | `_opsprobe_probe.txt` |

- `db_export_tmp.php` / `_db_export_tmp.php` are no longer probed at all: a name a sync run
  also writes cannot be evidence about the host. The `export_tmp` name shape they were
  isolating survives as `_opsprobe_export_tmp.php`, so the diagnostic question is unchanged.
- Cleanup is now its own step, `Delete probes`, with `if: always()`, in the same job, with the
  same FTP secrets. It also removes the legacy unprefixed names, because a run of the previous
  version that failed mid-step never reached its inline cleanup. It deliberately does **not**
  `rm` `db_export_tmp.php` / `_db_export_tmp.php`: a `rm` on a live runner name could delete
  the real export script while a sync run is using it.
- After the delete, each cleanup step re-fetches its own stub names and fails (`::error::` +
  exit 1) if any still answers 200. The put path on this host already lies about success, so
  the delete path is not taken on trust.
- The probe purpose, FTP host, credential secrets and `runs-on` pool are unchanged.

## Test

`tests/test_ops_probe_names.py` (stdlib + PyYAML, no new deps) reads both YAMLs and asserts:

1. no upload destination equals `db_export_tmp.php`, `_db_export_tmp.php`, or any
   `scripts/sync/*.php` basename (read from the tree, not hardcoded);
2. every probe upload name starts with `_opsprobe_`;
3. each workflow's delete step carries `if: always()`, sits after the upload step, and removes
   every name that step uploaded;
4. **no single step both plants and deletes a stub.** `if: always()` is per step: a step that
   uploads and then `rm`s in one body cannot skip its delete independently of its plant, which
   is why the original inline cleanup was skipped whenever the probe step failed. This one
   fails on the parent commit's files (both worked that way) and pins the split from the
   direction that matters.

What `if: always()` still does not cover, stated in the test module so the bound is explicit:
a run cancelled by `cancel-in-progress`, a job killed by `timeout-minutes`, or a dead runner
runs no `always()` steps. Neither workflow sets `concurrency`, so the first does not apply;
the 10-minute `timeout-minutes` kill can, and a stub abandoned that way stays served until a
sweep removes it (Home-89 owns that reaper, not this change). `always()` makes the ordinary
failure paths safe, which is the improvement over the inline `rm`.

Only `put ... -o <name>`, a `for <var> in <names>` loop whose body writes `/tmp/<var>`, and
`rm -f <names>` are inspected — free text is ignored, because both workflows document the
collisions in comments and a substring scan would be red on a correct file. ("No probed
upload found" guards fail loudly if the parse stops matching, so a test cannot silently pass
by checking nothing. The `/tmp/<var>` condition matters: the delete step's own residue loop
iterates names too, and reading that as an upload would report the cleanup step as planting
what it deletes.)

The bound on `if: always()`, stated in the module docstring so nobody mistakes it for a
guarantee: it does not run when a run is cancelled by `cancel-in-progress`, when the job is
killed by `timeout-minutes`, or when the runner dies. Neither workflow sets `concurrency`;
the 10-minute `timeout-minutes` kill can still abandon a stub, and sweeping that residue is a
different card (Home-89).

## Verification

Pre-change (`git checkout HEAD~1 -- <the two workflows>`, test in place):

```
$ python -m pytest tests/test_ops_probe_names.py -q
4 failed in 2.35s
FAILED test_no_probe_uploads_a_name_a_sync_run_owns
FAILED test_every_probe_name_carries_the_non_colliding_prefix
FAILED test_deletion_is_a_separate_step_that_always_runs
FAILED test_no_step_both_plants_and_deletes_a_stub
```

Post-change:

```
$ python -m pytest tests/test_ops_probe_names.py -q
4 passed in 2.48s

$ actionlint .github/workflows/ops-ftp-names.yml .github/workflows/ops-ftp-php-test.yml
rc=0

$ ruff check tests/test_ops_probe_names.py
All checks passed!
```

Both workflows use no `concurrency` key, so the `.github/actionlint.yaml` `queue` exemption is
not involved. No `db-sync-to-mirror.yml` / `db-sync-bidirectional.yml` change here — their
cleanup is another card.
