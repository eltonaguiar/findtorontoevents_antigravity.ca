# 2026-12-02 — bound the two commit steps that were killed as 'cancelled'

Both jobs already had `cancel-in-progress: false`; the cancellations were **job timeouts**
reported by GHA as `cancelled`, not concurrency cancels.

- `kalshi-snapshot.yml`, run 46883569426: `Commit snapshot (only when changed)` hung 1172 s.
  `safe_push.sh` has `TOTAL_BUDGET=600` but only checks it at the top of the retry loop
  (per-iteration ~180 s x 5 retries ~1170 s), so the 20-min job timeout killed the job.
  Added `timeout-minutes: 11` to the step; a stuck push now fails the step cleanly.
- `etf-trend-forward-month-end.yml`, run 46762710790: `Commit the ledger record`
  (`git-auto-commit-action`) hung 555 s and the 10-min job timeout killed the job.
  Job timeout is already 15 on main; added `timeout-minutes: 8` to the step.

No data or logic changed. A hung push now fails the step with a normal `failure`
instead of consuming the whole job budget and surfacing as `cancelled`.
