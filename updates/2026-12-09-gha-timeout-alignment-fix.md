# GHA timeout/budget alignment fix — 2026-12-09

## What was broken

From the 2026-12-09 scheduled-workflow deep dive (all 336 scheduled+active
workflows reviewed against the Dec usage export + live run logs):

- `genome-daily-pipeline.yml`: every job capped at `timeout-minutes: 30`
  while the measured average run is 26.0m — normal variance alone produced
  timeout failures (13.04% fail, 253.9 wasted minutes in the export window).
- `gha-summary-report.yml`: job cap `timeout-minutes: 360` against a
  measured 7.7m average over 39 runs. The oversized cap masked hangs
  instead of failing fast (historical 36.36% fail was rebase starvation,
  since addressed by `safe_commit_push.sh`).
- `copy-trader-intelligence.yml`: commit-step budgets `MAX_TOTAL_SECONDS=1500`
  / `GIT_NET_TIMEOUT=600` were exhausted by fetch contention on the 6GB tree
  (e.g. run 48181328790 died after a 419s fetch). The index-only
  `safe_commit_push.sh` path was already in place; the budgets were not
  sized as genuine retry allowances.

## What changed

- `genome-daily-pipeline.yml`: `timeout-minutes: 30 → 45` (4 jobs).
- `gha-summary-report.yml`: `timeout-minutes: 360 → 60` (with comment).
- `copy-trader-intelligence.yml`: `MAX_TOTAL_SECONDS: "1500" → "2400"`,
  `GIT_NET_TIMEOUT: "600" → "900"`.

No logic, cadence, or step changes. Pip cache (#1767) and 2-hour cadence
(#1755) for copy-trader had already landed separately and are untouched.
Peer fixes for `audit-dashboard` (`e8419d1`) and `backfill` (`549de98`)
were already on main and intentionally not duplicated.

## Verification

- YAML parse: all 3 files load cleanly.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py tests/test_schedule_guard_invariant.py -q -p no:seleniumbase` → **60 passed**.
- Diff limited to the 7 lines above (`git diff --stat`: 3 files).
- PR: #1779 `fix/gha-top-fixes-20261209`.
