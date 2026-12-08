# Repair recording workflows' action pin floor

## What was broken

Full logs from failed Workflow lint run `48178472544` identify four action pins
below the existing v7 fleet floor: checkout and setup-python in both
`backfill.yml` and `signal-recorder.yml`. The existing pin ratchet failed with
**1 failed, 8 passed**, matching a local reproduction on latest main.

This also blocks unrelated PRs, including the separately proposed cache-integrity
repair #1683. It is not a failure introduced by that cache change.

## What changed

Only those four action references change from v6 to v7. The floor test and all
its assertions remain unchanged. Python versions, schedules, permissions,
secrets, concurrency, scripts, and recent peer fixes to bounded safe-push
handling are preserved.

## Verification

- Before fix: `python3 -m pytest tests/test_action_pin_baseline.py -q`:
  **1 failed, 8 passed**, with exactly the four v6 pins identified in the full log.
- After fix:
  `python3 -m pytest tests/test_action_pin_baseline.py tests/test_workflow_lint_gate.py -q`:
  **21 passed**.
- `actionlint -no-color -shellcheck= .github/workflows/*.yml`: **passed**.
- `python3 tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`:
  **passed**, 242 baseline silent steps and 47 annotating steps; no new exemption.
- `python3 tools/gha_stagger_minute_zero.py --verify`: **passed**, zero offending crons.
- `python3 tools/gha_dead_endpoint_guard.py`: **passed**, 420 active workflows and
  zero references to the three retired paths.
- `git diff --check`: **passed**.
- Independent review quoted all four original v6 references verbatim and found
  no significant issue in the four-reference correction.

Fresh PR/main CI is recorded separately; the local checks above are not claimed
as remote success. Scheduled production writers were not manually dispatched,
and their business outputs are not certified by this pin-only repair.
