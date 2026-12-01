# Backtest Trades Import — schedule the dead producer, and fix a pre-flight query that would have failed

**Date:** 2026-12-01
**Branch:** `fix/bt-import-schedule` off `origin/main` (`0264e3d304df`)
**Status:** fix authored + verified; PR pending

---

## 1. What was broken

`DB Freshness Guardian` was the **only unrecovered failure** in a 300-run Actions
window (`function: tools/gha_web_census.py`, zero API quota). Reading its raw log
(`gh api /repos/.../actions/jobs/142691861683/logs`, 332 lines) showed the check
was not misconfigured — it was reporting the truth:

```
##[error]DB freshness RED -- genuine staleness in: backtests.
         backtests: minutes_stale=291711.9 (last=2026-05-13 00:03:45)
```

Six checks in `audit_dashboard/data/db_freshness.json`; five were fine:

| check | status | minutes_stale |
|---|---|---|
| live_picks | GREEN | 34.7 |
| resolver_outputs | GREEN | 31.4 |
| signal_outcomes | GREEN | 85.5 |
| intrabar_resolution | YELLOW | 403.0 |
| status_standardization | GREEN | — |
| **backtests** | **RED** | **291,147** |

Independently reproduced against the live DB, not taken from the log:

```
max_id: 32724171 | latest imported_at: 2026-05-13 00:03:45
staleness_days: 202.7        approx_rows: 34,619,493
```

Root cause: `audit_trail/import_backtest_trades.py` is the only writer of
`bt_backtest_trades`, and until this change **no workflow invoked it**
(`grep -rln import_backtest_trades .github/workflows/` → no match). It was a
hand-run script, last executed 2026-05-13. The guardian has been correctly RED
for 202 days and was dismissed as CI noise — the failure was real the whole time.

## 2. What I changed

Two things, both in `.github/workflows/backtest-trades-import.yml`:

1. **Added the missing schedule** (the file already existed untracked on disk,
   authored in-session but never committed — so it had never run and GitHub
   returned 404 for `.../workflows/backtest-trades-import.yml/runs`). Commit it
   so the daily `41 5 * * *` cron becomes real.

2. **Fixed a pre-flight defect that would have failed the first run.** Both the
   pre-flight and post-flight steps ran:

   ```sql
   SELECT MAX(id), MAX(imported_at) FROM bt_backtest_trades
   ```

   `MAX(imported_at)` has **no index**, so it full-scans 34.6M rows. Measured:

   | query | result |
   |---|---|
   | `SELECT MAX(id)` (PK) | `32724171` in **0.01s** |
   | `SELECT MAX(imported_at)` | `OperationalError (2013)` after **60.1s** — server dropped the connection |

   Shipping that unchanged means the very first scheduled run dies at pre-flight
   and the import never executes — a fix that repairs nothing while looking like
   one. Replaced with the primary-key-ordered read, the same pattern
   `tools/db_freshness_check.py` was already patched to use on 2026-12-01T04:30Z:

   ```sql
   SELECT MAX(id),
          (SELECT imported_at FROM bt_backtest_trades ORDER BY id DESC LIMIT 1)
   FROM bt_backtest_trades
   ```

   Verified stable across 3 fresh connections: `(32724171, 2026-05-13 00:03:45)`
   in **0.01s** each.

## 3. Verification

- `audit_trail/import_backtest_trades.py --dry-run` → **3,355 rows ready**
  (3,328 CRYPTO / 27 EQUITY). No writes. Matches the workflow header's claim.
- Patched pre-flight query: 0.01s × 3, correct values, no residual
  `MAX(imported_at) FROM` in the file (`grep -c` → 0).
- Workflow YAML parses; 8 steps; `concurrency.cancel-in-progress: false`
  (correct — this workflow writes to the DB, so it must not self-cancel).
- PR #1273 at `8d3b21d92187`: 5/5 check-runs `success`, including
  `test (3.11)` and `test (3.12)`.

## 4. What this does NOT fix (recorded up front, not discovered later)

1. **99% crypto.** 3,328 of 3,355 rows are CRYPTO; only 27 EQUITY. A successful
   import turns the alarm green without restoring equity/futures backtest
   coverage. Separate task.
2. **4 of 8 declared sources are zero-byte** and yield `no such table`:
   `paper_trading/data/paper.db`, `KIMI_RISEOFTHECLAW/data/{signal_tracker,kimi_trading}.db`,
   `sandbox/data/opposite_day.db`. Separate task.
3. **`bt_backtest_runs` is separately stale** at `imported_at 2026-03-06`, and
   `at_large_backtest_results` / `at_incubator_backtest_results` at 2026-05-06.
   The freshness check only looks at `bt_backtest_trades`, so those stay
   invisible after this fix.

## 5. Why the alarm should stay RED until the import actually runs

The correct sequence is: land the schedule → let the 05:41 UTC run import →
`DB Freshness Guardian` goes green on its own. Manually inserting rows to silence
the alarm would reproduce the root cause (a hand-step nobody repeats). No
workflow, no threshold, and no check was weakened by this change.

## Reproduce

```bash
# the failure
gh api "/repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/jobs/142691861683/logs" \
  | grep -i 'freshness RED'

# the staleness, independently
python3 -c "
import sys; sys.path.insert(0,'.')
from tools.db_env import get_backtests_creds
import pymysql
k = get_backtests_creds()
c = pymysql.connect(**{x:k[x] for x in ('host','user','password','database','connect_timeout','read_timeout')})
with c.cursor() as cur:
    cur.execute('SELECT MAX(id), (SELECT imported_at FROM bt_backtest_trades ORDER BY id DESC LIMIT 1) FROM bt_backtest_trades')
    print(cur.fetchone())"

# the readiness
python3 audit_trail/import_backtest_trades.py --dry-run
```
