# main red: clear-channel-command pinned below the action floor

**Date:** 2026-12-08
**Blocks:** the `actionlint` job on every open PR (the failure is on `main`)
**Test:** `tests/test_action_pin_baseline.py::test_no_workflow_pins_a_tracked_action_below_its_floor`

## What broke

`clear-channel-command.yml` was added today (`b471347f6a8e` / `30f87f1678e0`) with
`actions/checkout@v6` and `actions/setup-python@v6`, but the fleet floor moved to v7
earlier the same day (`56da9606d2b8` checkout, `fa41a9590ce2` setup-python, both
"raise the floor with it"). The pin-floor ratchet now fails on `main`:

```
.github/workflows/clear-channel-command.yml:59 pins actions/checkout@v6 (floor v7)
.github/workflows/clear-channel-command.yml:62 pins actions/setup-python@v6 (floor v7)
```

Because the ratchet runs in the shared `actionlint` job, **every** open PR shows this
red even when its diff never touches that file.

## Fix

Both pins move to `v7`, the versions every other workflow already uses.

## Verification

```
python -m pytest tests/test_action_pin_baseline.py -q    # 9 passed (was 1 failed, 8 passed)
```

## Note

This is a one-file, two-line change made deliberately small: it is the only thing
standing between the fleet and a green lint job. The unrelated cleanup work (dead
workflow scripts, residue files) is in PR #1667 and does not touch this file.
