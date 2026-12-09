# Pin-floor sweep: 13 workflows carried pins below the fleet floor

**Date:** 2026-12-08
**Gate:** `tests/test_action_pin_baseline.py::test_no_workflow_pins_a_tracked_action_below_its_floor`

## What broke

PR #1644 (`fix/cancelled-ops-workflows`) merged with pins from before the floor moved
to v7 (checkout #1597, setup-python #1601), reintroducing:
`backfill.yml:21/27` and `signal-recorder.yml:30` on `@v6`.

Because the ratchet runs in the shared `actionlint` job, this reddens **every** open PR,
not just branches that touch those files. The same drift was already visible on
`clear-channel-command.yml` (fixed in this PR too).

## Fix

Every below-floor pin is raised to the floor read **directly from the gate's
`MIN_MAJOR` map**, so the fix and the gate cannot disagree:

| Files | Change |
|---|---|
| `backfill.yml`, `signal-recorder.yml` | checkout v6→v7, setup-python v6→v7 |
| `clear-channel-command.yml` | checkout v6→v7, setup-python v6→v7 |
| 10 `.disabled` residue files | same bumps |

The `.disabled` files are included deliberately: they are one `mv` away from
reintroducing the drift, and bumping them costs nothing.

## Why a regex is safe here

The first attempt at this sweep stripped indentation (`uses:` at column 0) and produced
invalid YAML in `backfill.yml` / `signal-recorder.yml` — caught immediately by
`yaml.safe_load` over all 421 files, which is now part of the verification below. The
committed version preserves the leading whitespace and only rewrites the major segment.

## Verification

```
python -c "import yaml,glob; [yaml.safe_load(open(f)) for f in glob.glob('.github/workflows/*.yml')]"
python -m pytest tests/test_action_pin_baseline.py tools/tests/test_audit_deploy_per_target.py \
                 tests/test_cost_readers_fail_loud.py tests/test_dsr_trial_baselines.py \
                 tests/test_trade_unit_conformance.py tests/test_workflow_lint_gate.py \
                 tests/test_concurrency_queue_policy.py -q
# 84 passed
```
