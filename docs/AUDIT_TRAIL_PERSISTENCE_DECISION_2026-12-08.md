# Audit-trail persistence: decision and wiring (2026-12-08)

**Issue:** #1564 item E — `data/audit_trail.db` matches `.gitignore:278` (`**/*.db`),
so the `git add data/audit_trail.db ...` line in `quan-engine-live.yml`'s
"Commit results" step has always staged nothing while the step reported success.

**Decision: option (b) — persist to MySQL.** The SQLite database stays ephemeral
(it is a per-run working file, not a data store). Every audit row is written to
`ejaguiar1_stocks.at_raw_picks` / `at_aggregation_runs` by
`audit_trail/recorder.py`'s dual-write (`audit_trail.mysql_client`), which is the
same persistence the rest of the audit pipeline uses and the only option the
dashboard can query.

## Why (b) and not (a) or (c)

| Option | Verdict | Reason |
| --- | --- | --- |
| (a) `git add -f` the DB | rejected | Unbounded binary growth in a repo already under bloat lockdown, WAL churn (`.db-wal`/`.db-shm` are separately ignored at lines 61-62 and 390-391), and a merge conflict on every concurrent cycle push. Force-adding also sets the precedent that the ignore rule can be bypassed. |
| (b) MySQL sync | **chosen** | No repo growth; matches `at_*` pipeline; queryable by `/audit`; code path already existed and was already receiving rows. |
| (c) workflow artifact | rejected | Cheap but not queryable by the dashboard and expires with retention; would leave `/audit` attribution still unfixed. |

## What was actually true before this change — correct the issue text

Item E's conclusion ("the 06:28Z `run_id=8debe53a` no longer exists anywhere")
was wrong. The audit rows *were* already reaching MySQL; what never happened was
the git commit of the SQLite file. Verified read-only against
`ejaguiar1_stocks` on 2026-12-08:

```sql
SELECT COUNT(*), MIN(recorded_at), MAX(recorded_at)
  FROM at_raw_picks WHERE source_system='QuanEngine';
-- 62 | 2026-12-08 06:28:07 | 2026-12-08 11:49:33

SELECT run_id, started_at, finished_at, status, raw_picks_count
  FROM at_aggregation_runs WHERE run_id='3fa125a1-f0fd-4d28-9ec3-9255c3ed2e05';
-- 3fa125a1-... | 11:49:31 | 11:49:33 | COMPLETED | 6
```

So the defect was narrower than reported: the git step was a permanent no-op,
but the persistence requirement was already met by the recorder's MySQL
dual-write. The real gap was that **nothing ever checked** — the write is
fire-and-forget (`except: log.warning`), the push step is
`continue-on-error: true`, and no step read the run back. A silent MySQL outage
would have looked exactly like success.

## What changed

1. `quan_engine/audit_push.py`
   - writes `quan_engine/data/last_audit_run.json` (`run_id`, `recorded`,
     `skipped`, `pushed_at`) on every successful push, so CI can verify *this
     cycle's* run rather than trusting the fire-and-forget path;
   - `verify_mysql_persistence(run_id, expected)` queries
     `at_raw_picks` by `aggregation_run_id` and `at_aggregation_runs` by
     `run_id`, returning `ok` / `missing` / `partial` / `error` / `skipped`;
   - CLI: `--verify-run <run_id|file>`, `--verify-last-run`,
     `--max-age-minutes` (default 120, rejects a stale evidence file so a cycle
     that pushed nothing cannot borrow the previous cycle's run),
     `--require-mysql` (exit 2 when not persisted).
   - Credentials resolve through `tools.db_env.get_stocks_creds` when it is
     importable, and through an inline mirror of the same order
     (`DB_PASSWORDS_JSON` → `MYSQL_PASSWORD` → `DB_STOCKS_PASSWORD` →
     `DB_PASS_STOCKS` → `DB_PASSWORD` → `AUDIT_DB_PASS`) when it is not — the
     workflow's sparse checkout has no `tools/` directory, which is exactly how
     the first run of the verify step failed (`No module named 'tools'`). No
     literal fallback password.
2. `.github/workflows/quan-engine-live.yml`
   - installs `pymysql` explicitly (the dual-write no longer pip-installs at
     runtime);
   - removes the dead `git add data/audit_trail.db …` line and documents why;
   - adds **"Verify audit trail persisted to MySQL"** after "Commit results":
     `python -m quan_engine.audit_push --verify-last-run --require-mysql`.
     This step is **not** `continue-on-error`, so a cycle whose picks did not
     land in MySQL is red (the JSON commits still happen first).
3. `tests/test_audit_push_mysql_verify.py` — 17 tests covering ok / missing /
   partial / error / no-credentials / stale evidence / exit codes, with a fake
   connection (no network).

## Verification

- `pytest tests/test_audit_push_mysql_verify.py` → 17 passed.
- Real end-to-end check of the new code path against the live DB:
  `python -m quan_engine.audit_push --verify-run 3fa125a1-… --require-mysql`
  → `{'status': 'ok', 'rows': 6, 'run_status': 'COMPLETED', …}`, exit 0.
- Negative control with a nonexistent run id → `status: missing`, exit 2.
- Post-merge: the workflow's new verify step must be green on the next
  scheduled run; that run's log line `MySQL verification: {'status': 'ok', …}`
  is the proof for item E.

## Out of scope / follow-ups

- `git add quan_engine/data/quan_engine.db || true` in the same step is the
  same kind of permanent no-op (`**/*.db`); it is left untouched here because
  whether QuanEngine's SQLite state should be tracked, synced, or discarded is a
  separate persistence decision.
- SQLite remains the per-run write target inside `audit_trail/recorder.py`; do
  not "fix" that file back into git.
