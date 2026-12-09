# CI Tests collection error: tests/test_family_trials.py outlived its function

**Date:** 2026-12-09
**Scope:** `tests/test_family_trials.py` (deleted)

## What was broken

`main` push run 48193008060 (`test (3.11)` / `test (3.12)`) died at **collection**:

```
ERROR collecting tests/test_family_trials.py
ImportError: cannot import name 'check_family_trials' from 'tools.hub_prereg_forward'
!!!! Interrupted: 1 error during collection !!!!
```

A collection error interrupts the whole `pytest tests/ paper_trading/tests/
alpha_engine/tests/ tools/tests/` invocation, so no test in the gate ran - the same
"every PR is red for a reason unrelated to the PR" shape as the fixtures bug.

`c1e400d7` (PR #1618, "read the Bonferroni denominator from the registry") moved the
declared-vs-computed family-trial binding into `tools/prereg_bar.py` and deleted
`check_family_trials` from `tools/hub_prereg_forward.py`, but left
`tests/test_family_trials.py` importing the removed function. Nothing else in the
tree references either name.

## What changed

- Deleted `tests/test_family_trials.py`. Its subject is now covered by
  `tests/test_prereg_bar.py` (`test_denominator_is_declared_in_the_registry`,
  `test_denominator_must_reconcile_with_the_registrys_own_rows`,
  `test_missing_family_entry_is_unknown_not_a_row_count`) and
  `tests/test_prereg_bar_parity.py`.

## Verification

- `grep -rn "check_family_trials\|test_family_trials"` over `*.py *.txt *.yml *.json *.md`
  returns nothing after the delete.
- `pytest tests/test_prereg_bar.py tests/test_prereg_bar_parity.py` - 15 passed,
  1 skipped (the skip needs an external review checkout).
- The `pull_request` run of this PR collects and runs the full suite.
