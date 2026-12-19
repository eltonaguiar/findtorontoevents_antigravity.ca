# 2026-12-19 - COVERAGE_LIMITS snapshot refresh (CI unblock)

## What was broken
`tests/test_coverage_limits_doc.py::test_snapshot_is_within_tolerance_of_the_current_ledger`
failed on main (run 50464634310, 2026-12-19T08:20Z) and on every PR built on it:
the machine-readable block in `CONTEST/ROUND_01_2026-11-23/COVERAGE_LIMITS.md`
said `coverage.covered = 3028` while `audit_dashboard/data/audit3_ledger.json`
carried `selection_alpha.covered = 3213` (185 rows = 5.76% > the 5% band).

## What changed
- Re-read the ledger (`generated_at` 2026-12-19T06:34:58Z) and updated the block:
  covered 3028 -> 3213, scored_rows 8886 -> 8305, total_closed_picks 14997 -> 16536,
  universe unchanged at 3500; rates recomputed (0.918 / 0.502 / 0.387 / 0.194).
- `snapshot.captured_at_ref` -> 05ceeee730dc (origin/main at capture) and
  `snapshot.ledger_generated_at` -> the ledger timestamp.
- Appended an observation-log entry; the dated 2026-11-23 analysis prose is untouched.

## Verification
`python -m pytest tests/test_coverage_limits_doc.py -q` -> 11 passed.
