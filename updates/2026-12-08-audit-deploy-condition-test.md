# main red: deploy-condition test pinned the pre-#1633 contract

**Date:** 2026-12-08
**Blocks:** every open PR (the failure is on `main`, so every branch inherits it)
**Test:** `tools/tests/test_audit_deploy_per_target.py::test_deploy_step_still_runs_after_an_upstream_failure`

## What broke

PR #1633 ("Gate recording-time stamps: a page cannot pin vintage/generated_at ahead
of now", commit `1a2d8a94bd28`) narrowed the dashboard publish condition in
`.github/workflows/audit-dashboard.yml`:

```diff
-        if: always()
+        if: always() && steps.recording_stamps.outcome != 'failure'
```

The intent is right: if the recording-stamp gate ran and failed, the run must not
publish a page whose vintage/generated_at is ahead of now. But the test asserted the
old contract exactly:

```python
assert deploy_step.get("if") == "always()", (
    "FTP publish must not be skipped because the commit/push above it lost the race")
```

So the gate change turned `main` red on every push and PR, and the message pointed at
the wrong thing — it reads as a regression about race-condition starvation, when the
actual change is a deliberate publish-blocking safety gate.

## What changed

`tools/tests/test_audit_deploy_per_target.py` now pins both halves of the contract:

* `test_deploy_step_still_runs_after_an_upstream_failure` — the condition must start
  with `always()` (the race protection this test exists for), and the **only** clause
  allowed to narrow it is `steps.recording_stamps.outcome != 'failure'`. Any future
  clause is still rejected, so the test has not been weakened into "starts with always".
* `test_deploy_step_is_blocked_when_the_recording_stamp_gate_failed` (new) — asserts
  the stamp clause is present, so nobody silently drops the gate that #1633 added.

Both halves are pinned, so the next agent can move either side deliberately but not
accidentally.

## Verification

```
python -m pytest tools/tests/test_audit_deploy_per_target.py -q
```

## Not in scope

`tests/test_cost_readers_fail_loud.py::test_forward_progress_page_never_says_zero_bps_for_a_null_cost`
is the other `main`-level red in the same CI job (the cost fixture predates the
mandatory horizon block from `d561600b69bb`). It is covered by PR #1656; `main` stays
red on CI Tests until that lands.
