# Auto-Shutdown Monitor: non-gating BLOCKED verdict for blocked sources

## What was broken

`tools/auto_shutdown_monitor.py` (workflow `.github/workflows/auto-shutdown-monitor.yml`)
judged every source on its last 100 closes and never consulted
`audit_trail.quality_gates.BLOCKED_SOURCE_SYSTEMS`. Run 52255538448 (2026-12-28
08:19Z) failed CI with exactly 2 HARD_STOP rows - `QuanEngine` and
`bond_scanner` - and both are already hard-blocked in quality_gates (their picks
are hidden from every view). Both had 0 open picks, so there was nothing left to
stop: the gate was failing on bookkeeping.

## What changed

- `check_source()` now emits the non-gating verdict `BLOCKED` when a source
  would otherwise be `HARD_STOP` **and** `is_blocked_source_system(source)` is
  true. Every numeric field (n, wr, rolling_sharpe, drawdown_path_sigma, ...)
  stays in the JSON as evidence; only the verdict word changes. The reason line
  does not contain the substring `HARD_STOP`, so the workflow's
  `grep HARD_STOP` gate no longer matches that row.
- The blocked-source predicate is imported lazily from
  `audit_trail.quality_gates`: the monitor still imports and runs without the
  audit_trail package or a DB. Any failure (unimportable module, predicate
  raising) reads as *not blocked* and warns on stderr, leaving `HARD_STOP`
  exactly as before.
- The console report prints blocked rows with a 🔒 icon and `[BLOCKED]`, and
  keeps them out of the "Problems" count (like `STALE_EVIDENCE`), and includes
  them in the `--diagnose` breakdown.
- No thresholds, constants, or shared helper changed. `RETIRED`,
  `STALE_EVIDENCE`, `OK`, `DEMOTE_TO_PAPER` and `ALERT` are untouched.

This is a **contract-change proposal** for owner review, not a silent gate
loosening: issue #2854 forbids closing it by loosening the monitor gate,
weakening the 20% threshold, or deleting it. Nothing is loosened for a source
that is not blocked.

## Verification

- `python -m pytest -q tests/test_auto_shutdown_monitor_drawdown.py` - 53 passed
- `python -m pytest -q tests/test_auto_shutdown_monitor_blocked.py` - 6 passed
  (new: blocked source with HARD_STOP closes -> BLOCKED, reason has no
  `HARD_STOP`; same closes unblocked -> HARD_STOP; `QuanEngine` folds to blocked
  and `alpha_engine` does not; raising predicate -> HARD_STOP; unimportable list
  -> HARD_STOP; end-to-end report prints only the unblocked row as HARD_STOP)
- `python -m pytest -q tests/test_real30_repro.py` - 4 passed
- Existing tests that used `bond_scanner` as their "live dead source" now use
  `unblocked_scanner`, since `bond_scanner` is by definition blocked.
