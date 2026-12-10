# Clear-channel Discord commands commented out — 2026-12-10

## Owner instruction

"MANAGE_MESSAGES grant — NOT HAPPENING. All Discord commands need to be
commented out." (owner, 2026-12-10, re the pending NEEDS-OWNER item on
`clear-channel-command` from the dedup evidence pass.)

## What changed

`.github/workflows/clear-channel-command.yml` only:

- **Preflight probe step:** the `clear_channel_command.py --probe-permissions`
  invocation and its output parsing are commented out; the step now writes
  `status=disabled / manage_messages=disabled` outputs and an explicit
  disabled notice, so downstream conditions evaluate safely (clear step
  skipped, owner-action step skipped).
- **Clear Channel step:** the `python signal_aggregator/clear_channel_command.py …`
  line is commented out; the step echoes a disabled notice instead.
- **Permission-probe-failed step:** its `::error::` + `exit 1` lines are
  commented out (with the disabled preflight, `status != 'ok'` is now the
  designed state, not a tooling failure).
- **Dry-run step:** notice text corrected to state disabled-by-owner
  (its echo previously claimed probe results that no longer exist).
- Header comment records the instruction and how to re-enable (uncomment
  the marked blocks).

No Discord API calls remain in active (uncommented) run blocks. Checkout,
setup-python, pip-cache and install steps are untouched (no Discord calls).

## Verification

- YAML safe_load clean; step list inspected (no uncommented Discord command
  invocations remain — grep for `clear_channel_command.py` returns only
  commented lines).
- Post-merge proof: next manual dispatch concludes success as a no-op with
  the disabled notices in the log/summary; nothing is deleted.

Dedup record: `WORKFLOWS/clear-channel-command/REVIEW.md` in GHACTIONS
(PR #36) updated with this addendum; sheet row 74 moves NEEDS_ACTION →
DONE with VerdictNote recording the owner decision.
