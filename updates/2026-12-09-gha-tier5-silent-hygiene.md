# GHA Tier-5 hygiene (daily-picks/miracle queue+timeout, crypto-smart fetcher deps) — 2026-12-09

## What was broken

Follow-up to the Silent-7 set from the 2026-12-09 sweep. On re-inspection
against current main, most were already hardened by peer fixes landed
the same day — verified, no change needed:

- `blacklist-reconciler`: vacuous-fail step already present
  (NO_LIVE_DATA majority → exit 1).
- `cross-db-audit`: `tools/cross_db_consistency.py` already exits 1 on
  vacuous audit (matched=0 with orphaned live strategies).
- `master-picks-health`: `signal_aggregator/send_health_score.py`
  already logs exception + exits non-zero on send failure.
- `hyro-daily`: pipefail + prop-challenge gate step already fails
  loud on import errors (warn only when module absent).
- `daily-picks-snapshot` Step 1 / `daily-miracle-scan` Step 1:
  producer steps already exit 1 on empty/error/FAILED payloads.

Remaining hygiene defects fixed here:

- `daily-picks-snapshot.yml`: job `timeout-minutes: 3` against
  30s+15s×3 curl budgets (tail-risk kills), and
  `cancel-in-progress: true` on a scheduled snapshot.
- `daily-miracle-scan.yml`: `cancel-in-progress: true` on a daily
  scheduled scan (overlap should queue).
- `crypto-smart-picks.yml`: `tools/coingecko_adv_fetcher.py` needs
  `requests`, but the workflow never installs it (guarded import →
  empty snapshot → exit 1 in the refresh step). Latest runs passed
  only because the runner image happened to provide `requests`.
  Added an explicit `pip install requests` step before the ADV refresh.

## What changed

- `daily-picks-snapshot.yml`: timeout 3→10, cancel-in-progress true→false.
- `daily-miracle-scan.yml`: cancel-in-progress true→false.
- `crypto-smart-picks.yml`: new "Install fetcher deps" step
  (`pip install requests`) before "Refresh CoinGecko ADV cache".

## Verification

- YAML parse: 3 files OK.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py tests/test_schedule_guard_invariant.py -q -p no:seleniumbase` → 60 passed.
- Re-run dispatches from this branch for all three workflows.
