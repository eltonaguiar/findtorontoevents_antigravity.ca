# GHA tracker: duplicate findings, and a merger for peer snapshots

Date: 2026-12-08
Files: `tools/gha_job_tracker.py`, `tools/gha_tracker_peer_merge.py` (new),
`tests/test_gha_tracker_findings_dedupe.py`, `tests/test_gha_tracker_peer_merge.py`

## What was broken

**1. Run-level findings were duplicated once per collection pass.**

`flaky_retry_pass` is a property of a *run* ("attempt 1 failed, attempt 2
passed"), not of a job, so `track_workflow` stores it with `job_id IS NULL`.
Nothing guarded that insert. The other cleanup path cannot help: `extract_logs`
deletes findings with `WHERE job_id=?`, which never matches a NULL job_id. So
every collection pass over the same run appended another identical row.

Measured on the live DB before the fix: `flaky_retry_pass` had 19 rows for 7
distinct findings — a 2.7x overstatement of that category. The same inflation
would pass straight into any peer cross-compare, which is exactly the number the
tracker is now being shared with other agents to compare.

`backfill_attempts` already had the correct guard (`SELECT 1 ... WHERE run_id=?
AND category='flaky_retry_pass'`), so this was an inconsistency between two
writers of the same finding, not a design decision.

**2. Peer snapshots had no merger.**

The protocol was documented (peers copy the DB read-only, analyse their copy,
drop a snapshot in `reports/gha_tracker/share/`) but the merge half was a hand
written SQL snippet run by hand. That does not survive an unattended drop box,
and the snippet deduplicated findings on `(run_id, category, sample)`, which
also collapses two *different jobs* in one run reporting the same evidence.

## What changed

`tools/gha_job_tracker.py`:

- `record_run_level_finding()` — one helper used by both `track_workflow` and
  `backfill_attempts`, so the two paths cannot drift again.
- `Store.dedupe_findings()` — runs on every open. Collapses on
  `(run_id, COALESCE(job_id,-1), category, sample)`. The NULL folding matters:
  a plain UNIQUE index treats NULLs as distinct, so run-level rows would never
  collide. Byte-identical repeats collapse; different evidence and different
  jobs do not.
- A **partial** unique index, `idx_find_runlevel ON findings(run_id, category,
  sample) WHERE job_id IS NULL`. Partial because a job-scoped duplicate is
  legitimate — two jobs hitting the same 404 URL in one run is two findings.
  This makes the old duplicate impossible even from a caller that forgets the
  helper.
- Dedupe runs *before* the index is created, so an already-dirty DB migrates
  instead of failing the `CREATE UNIQUE INDEX`.

`tools/gha_tracker_peer_merge.py` (new):

- Merges the **first** unmerged snapshot in `share/`, then reports and posts.
- Identity is the file's **SHA-256**, in a state file kept outside `share/` (a
  state file in the drop box would look like a peer snapshot to the next
  reader). A peer rewriting the same filename with new content is merged; the
  same bytes are never merged twice.
- `log_path` is imported as NULL. Copying a peer's absolute path would point this
  host's `--remine` at files that do not exist here.
- Refuses anything that is not a tracker DB (a drop box takes whatever lands,
  including truncated files and stray non-SQLite junk).
- Reports: rows added, runs/jobs/finding-keys only in the snapshot, a
  per-category breakdown of the keys it lacked, and **conclusion conflicts** —
  runs both sides hold where the verdict differs. That last one is the only
  difference that is an actual disagreement rather than a collection artifact.
- `--watch` polls; `--dry-run` reports without writing; `--include-own` opts
  into re-merging this host's own snapshots.

The report states, in its own text, that a snapshot-only row is not automatically
new activity: collection keeps only the latest runs per workflow, so an older
snapshot legitimately carries runs this DB has pruned and those come back as
restored history.

## Verification

Live DB (backup at `/tmp/gha_pre_dedupe_20261208.sqlite3` before the change):

| | before | after |
|---|---|---|
| findings rows | 326 | **314** |
| `flaky_retry_pass` rows | 19 | **7** |
| rows preserved despite same run+sample (different job) | — | 6 |

- `idx_find_runlevel` present; a second `Store` open removes 0 rows (idempotent).
- `python3 -m pytest tests/test_gha_tracker_findings_dedupe.py
  tests/test_gha_tracker_peer_merge.py -q` → **14 passed**.
- Two of those tests failed first and were right to: they inserted duplicates
  into an already-indexed DB. Rewritten to build a *pre-index* DB (the real
  legacy state) via `_legacy_rows`, which is what the migration actually faces.
- End-to-end smoke test on throwaway DBs: merge applied `+1 run / +2 findings`,
  reported 2 missing finding keys by category, flagged 1 conclusion conflict,
  second pass was a no-op, `--dry-run` changed nothing.
- One bug found and fixed during that smoke test: the first `cross_compare` used
  an *uncorrelated* `NOT EXISTS (SELECT 1 FROM main_keys)`, which is constant —
  it reported "0 keys missing" while two were missing. It was replaced with a
  correlated anti-join on the full key. Asserting on a plausible-looking zero is
  how that class of bug survives, so `test_cross_compare_reports_missing_keys_
  and_conflicts` now pins the real number.

## Not fixed here

- The tracker DB is a rolling window (latest N runs per workflow), so it is not
  an archive. A peer with a wider window will always look like it has "more".
- `data/audit_trail.db` is gitignored and the audit trail's commit step has
  always been a no-op (issue #1564 item E, still open).
