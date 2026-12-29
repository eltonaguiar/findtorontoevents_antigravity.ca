## Summary

The Auto-Shutdown Source Monitor (`tools/auto_shutdown_monitor.py`, run daily by
`.github/workflows/auto-shutdown-monitor.yml`) never consulted
`audit_trail.quality_gates.BLOCKED_SOURCE_SYSTEMS`. Run 52255538448 (2026-12-28)
failed CI on exactly two HARD_STOP rows - `QuanEngine` and `bond_scanner` - both
already hard-blocked (hidden from every view) and both with 0 open picks.

This adds a **non-gating `BLOCKED` verdict**: a source that would otherwise be
`HARD_STOP` and is in `BLOCKED_SOURCE_SYSTEMS` is reported as `BLOCKED`, with
every numeric field kept as evidence and a reason line that does not contain the
substring `HARD_STOP`. The same contract `RETIRED` and `STALE_EVIDENCE` already
use.

## This is a contract-change proposal, not a gate loosening

Issue #2854: "Do not close by loosening the monitor gate, weakening the 20%
threshold, or deleting this issue." Nothing is loosened for a source that is
not blocked - no threshold, constant or shared helper changed, and `OK`,
`DEMOTE_TO_PAPER`, `ALERT`, `RETIRED`, `STALE_EVIDENCE` and `HARD_STOP` logic
for unblocked sources are untouched. The owner decides whether a blocked
source should stop tripping the gate at all.

## Fail-safe

`is_blocked_source_system` is imported lazily from `audit_trail.quality_gates`
(the monitor still runs without the audit_trail package or a DB). If the import
fails or the predicate raises, the source is treated as *not blocked*, a
warning goes to stderr, and `HARD_STOP` is emitted exactly as before.

## Verification

- `python -m pytest -q tests/test_auto_shutdown_monitor_drawdown.py` - 53 passed
- `python -m pytest -q tests/test_auto_shutdown_monitor_blocked.py` - 6 passed
- `python -m pytest -q tests/test_real30_repro.py` - 4 passed
- No workflow change, so actionlint was not needed.
