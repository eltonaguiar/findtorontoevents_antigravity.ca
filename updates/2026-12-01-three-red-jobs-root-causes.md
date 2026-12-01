# Three red jobs, three different root causes

**Date:** 2026-12-01
**Files:** `tools/db_freshness_check.py`, `.github/workflows/alpha-engine-fast.yml`, `audit_trail/backfill_local_sources.py`
**Source:** `tools/gha_health_audit.py` over 1000 runs / 400 workflows (5 BROKEN, 4 recovered)

## 1. ALPHA ENGINE FAST — hourly red, four runs in a row

```
error: pathspec 'alpha_engine/data/closed_picks_fast.json' did not match any file(s) known to git
##[error]Process completed with exit code 1.
```

The commit step did `git commit -- $PATHSPECS` with **both** fast-variant files hardcoded.
When the variant produced only `active_picks_fast.json`, `git commit` treats the missing
path as a pathspec error and exits 1 — so a run that had done all its work correctly still
failed on the commit and never pushed.

**Fix:** build `PATHSPECS` from the files that exist on disk; exit 0 with a message when
there are none. The pathspec is still used on the commit, so the step remains structurally
unable to touch anything outside the two data files (the reason it was introduced).

## 2. DB Freshness Guardian — RED on a live feed

```
##[error]DB freshness RED -- genuine staleness in: resolver_outputs, backtests.
resolver_outputs: minutes_stale=4789.8 (last=2026-11-28 04:04:26)
```

`check_resolver_outputs` filtered:

```sql
WHERE status IN ('closed','CLOSED','resolved','RESOLVED','expired','EXPIRED')
```

`trading_picks` does not use those words. Its vocabulary is
`OPEN / ACTIVE / TP_HIT / SL_HIT / LOST / TIME_EXIT / EXPIRED`, so the filter matched the
discard bucket only. The newest `EXPIRED` row is 2026-11-28 04:04:26, while `TP_HIT`
(03:59), `SL_HIT` (03:08) and `LOST` (01:15) were resolving hourly in the same table.
That is a monitor reporting 3 days stale over a live feed, which trains everyone to ignore red.

**Fix:** measure the closed-status vocabulary (`CLOSED_STATUSES`), parameterised, and keep
the per-status breakdown so one dead bucket cannot speak for the whole resolver.

`backtests` RED (last 2026-05-13) is **left as is** — that is genuine dormancy, not a filter
bug, and silencing it would be the masking this guard exists to prevent.

## 3. The mirror's summary query (warning, not failure)

```
##[warning]Post-commit backfill summary query skipped ((2013, 'Lost connection to MySQL server during query (timed out)'))
```

The `run:` block in `outcome-resolver.yml` is echoed before it executes, so the
`::error ... backfill_local_sources failed` line in the log is the *script text*, not a
result — the step finished with `at_signal_outcomes mirror: OK`. The real defect is the
summary: it ran on a connection that had just spent ~100 s inserting 139,374 rows, which
MySQL had already dropped, so the first `COUNT(*)` raised 2013 and the whole report was
downgraded to a warning.

**Fix:** `conn.ping(reconnect=True)` before the summary; if `COUNT(*)` still fails, fall
back to `information_schema.TABLES` and label the number as an estimate (`~N
(information_schema estimate)`) instead of reporting nothing.

## Verification

- `py_compile` on both Python files; `yaml.safe_load` on the workflow; `bash -n` on the
  extracted `Commit fast variant data` block (32 lines) — all pass.
- `pytest -k "freshness or backfill"`: 86 passed, 8 skipped, 0 failed.

## Not fixed here (needs owner action, not code)

- **Refresh Movies Databases** — `HTTP 500 from /MOVIESHOWS3/log/api_status.php` on both
  `findtorontoevents.ca` and `torontoevent.net`. Server-side PHP fault.
- **DB Sync: findtorontoevents.ca → torontoevent.net** — the run says it plainly:
  "PERMISSION BLOCKER ... the import user cannot write 5 of 6 databases ... This is a
  missing MySQL grant, not a code fault." Needs cPanel → MySQL Databases → Add User To
  Database with ALL PRIVILEGES on deals/events/memecoin/news/sportsbet.
- **Validation Gates (P0.0h)** — failing only on branch
  `audit/variant-screen-pbo-inversion`, not on `main`; that branch is a scratch worktree.
