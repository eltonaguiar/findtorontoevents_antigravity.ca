PR 3 — live_pnl_tracker retry matrix / batching tests (tests/test_live_pnl_tracker.py additions)

What was broken / missing
-------------------------
`tools/live_pnl_tracker.py` was already hardened (PR4-era fix landed before this
PR series) with batched UPDATE commits (UPDATE_BATCH_SIZE=25), retryable-error
set (1205 lock wait, 1213 deadlock, 2006/2013 lost connection), fresh
connection per write batch, rollback-failure-no-mask, and split/quarantine
guard. However `tests/test_live_pnl_tracker.py` lacked explicit coverage for:
- deadlock (1213) retry path
- partial-batch failure atomicity tradeoff (earlier batches stay committed)
- reconnect recovery from 2006 "MySQL server has gone away"
- frozen-fixture PnL arithmetic for missing symbols, forward/reverse splits

What changed
------------
Added to tests/test_live_pnl_tracker.py:
- test_apply_updates_retries_deadlock_1213 — 1213 is retried, commit+rollback counted
- test_apply_updates_partial_batch_failure_commits_earlier_batches — permanent
  1045 raises immediately (not in retryable set); batch1's 25-row commit stays,
  batch2 raises on first attempt; rollback not swallowed
- test_apply_updates_reconnect_recovers_from_server_shutdown_2006 — 2006 triggers
  connect() reconnect, stale conn closed, fresh conn commits
- test_frozen_fixture_missing_symbols_and_splits_yield_consistent_pnl — pinned
  PnL arithmetic: LONG +5%, SHORT -5%, missing symbol pnl None; forward 4:1
  (302.09→75.5225) and reverse 1:7 (8.295→58.065) split adjustments land
  outside quarantine bands

Verification
------------
- 22/22 tests pass in 1.29s (pytest) on base `038b7cf5`.
- No production code changed — tests-only. All assertions exercise `_apply_updates`
  retry/rollback/reconnect semantics against `_FakeConn` and frozen arithmetic.

Production risk
---------------
None — test-only addition in a separate branch; no runtime path touched.

Rollback
--------
Revert commit on branch test/pr3-pnl-retry-matrix; no data migration.

Owner decision
--------------
None required. Safe to open PR against main; human/CI merge per repo policy.

Base SHA: 038b7cf59385981dc6af944e09bd5261e2830878
