# 2026-12-15 — edge-decay-check fix (issue #2293)

Fixes the three legs reported in #2293.

## What was broken

1. `.github/workflows/edge-decay-check.yml` passed `--fail-on-alert` only when
   the manual `fail_on_alert` input was `'true'`. Scheduled runs have no
   inputs, so the scheduled monitor always exited 0.
2. `tools/edge_decay_monitor.py` only checked tiers `S/A/B` in the
   `--fail-on-alert` branch (`main()`), and `rolling_edge_report()` gated
   `alert_any` on `tier in ("S", "A", "B")`. The tier with real data,
   `UNTIERED`, could be `CRITICAL`/`DECAYING` and still never alert.
3. The workflow had `permissions: contents: read` and no commit step. The
   committed `audit_trail/data/edge_decay_report.json` was the 2026-04-09
   snapshot while fresh results only existed as a workflow artifact.

## What changed

- `tools/edge_decay_monitor.py`:
  - Added `alert_tiers(report)` which returns every tier (including
    `UNTIERED`) whose status is `DECAYING` or `CRITICAL`.
  - `main()` `--fail-on-alert` now uses `alert_tiers()` and exits 1 for
    `UNTIERED` alerts too.
  - `rolling_edge_report()` sets `meta.alert_any_hf_tier = true` for
    `DECAYING`/`CRITICAL` in any tier (including `UNTIERED`).
  - Updated `--fail-on-alert` help text.
- `.github/workflows/edge-decay-check.yml`:
  - Scheduled runs always pass `--fail-on-alert`; manual dispatch still uses
    the `fail_on_alert` input. Input description mentions `UNTIERED`.
  - Added `permissions: contents: write` and checkout token.
  - Added a commit step (`safe_commit_push.sh`, `if: always()`) that commits
    the refreshed `audit_trail/data/edge_decay_report.json` (even when the
    monitor exits 1 on an alert) so the committed report stops being stale.
- `audit_trail/data/edge_decay_report.json`: regenerated with
  `python tools/edge_decay_monitor.py --json-out audit_trail/data/edge_decay_report.json`
  from the checked-in `alpha_engine/data/closed_picks.json`.

## Verification

- `python -m py_compile tools/edge_decay_monitor.py`
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_edge_decay_monitor.py -q -p no:cacheprovider`
- YAML parse of `.github/workflows/edge-decay-check.yml`.
