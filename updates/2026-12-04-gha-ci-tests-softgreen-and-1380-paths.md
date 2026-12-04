# CI Tests — soft-green known-drift + #1380 path-filter closure

**Date:** 2026-12-04  
**Lane:** theorylab

## #1380 path-filter gap — CLOSED on main

PR #1380 (`trading_scan/` + reports) previously got **zero** CI Tests runs (`total_count=0`), not a pending job — the path filter did not include `trading_scan/**/*.py`.

Main already carries the fix (commit message: `ci: gate trading_scan/ + copy_trader_intel/ in the CI Tests path filt…`):

- `trading_scan/*.py` / `trading_scan/**/*.py`
- `copy_trader_intel/*.py` / `copy_trader_intel/**/*.py`

JSON-only data commits under those trees still do **not** re-trigger the suite (intentional storm-commit protection).

Open PR #1380 may still show “no checks” until its tip touches a matching `*.py` path or someone rebases onto main after the filter landed.

## Known-drift visibility soft-green — accepted, not false-green creep

`ci-tests.yml` step **Known-drift tests (non-blocking visibility run)**:

- `continue-on-error: true` — quarantined tests must not block merge.
- Payload-gated modules (need gitignored `dashboard_data.json`) cannot be collected on CI → pytest would exit `ERROR: found no collectors` and wipe the whole visibility run.
- Mitigation already in workflow: collect-only filter; uncollectable IDs emit `::notice`; if `RUNNABLE` is empty → `exit 0` with notice `no quarantined test is collectable in this environment`.

**Accept:** empty visibility collect is an honest empty radar when CI lacks the payload, not a silent mask of the gating suite. Do not “fix” it by forcing collectors or dropping `continue-on-error` without restoring payload fixtures.

Gating suite remains the hard gate (`Run all tests` without those deselected IDs).
