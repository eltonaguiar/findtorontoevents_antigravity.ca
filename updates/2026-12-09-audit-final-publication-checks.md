# Audit FTP: require successful checks of the final bundle

## What was broken

[Run 48239164655](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48239164655/job/148124995933)
refused contradictory `claude_ml_moderate_mut` sidecar rows at 08:18:05 UTC,
then uploaded that rejected file to all three sites. Its FTP step ran despite
the failed commit/post-merge gate.

Main subsequently made the strict-JSON and recording-stamp checks run with
`always()`, but FTP still accepted any recording-stamp outcome except
`failure`, did not require strict-JSON success, and did not recheck the final
sidecar's publication labels.

## What changed

- Give the existing strict-JSON check an outcome ID.
- After the merge and existing content checks, run the existing
  `apply_dsr_probation_labels.py --check` against the actual sidecar.
- Require **success** from all three final checks before FTP. Failed, skipped
  or missing checks cannot authorize publication.
- Retain `always()` so a Git-only publication failure does not suppress FTP
  when the bundle itself passes validation.
- Preserve the separate economic anti-overfit gate after FTP. Correctly
  labelled PROBATION strategies remain publishable; no rows are deleted.

## Verification

The new tests failed against the original workflow. They execute the workflow's
actual final-label command against temporary valid-PROBATION, contradictory-row
and missing-sidecar fixtures, verify that it does not rewrite the input, and
require all final content-check outcomes in the FTP condition.

Validated in an isolated source snapshot based on
`353d1e90e340cbfdbadedd825f2567295bf5edf0`:

- `python3 -m pytest -q tests/test_anti_overfit_gate_2026_11_20.py tests/test_workflow_lint_gate.py`:
  **24 passed**, with 10 existing third-party Pandas deprecation warnings.
- `python3 -m pytest -q tests/test_push_with_cadence_backoff.py`:
  **11 passed** with inherited `GIT_CONFIG_*` variables removed only from the
  disposable-test subprocess, `GIT_CONFIG_GLOBAL=/dev/null` and
  `GIT_CONFIG_NOSYSTEM=1`. Without that isolation, two unchanged tests cannot
  inspect their temporary bare remotes because the host injects
  `safe.bareRepository=explicit`; the push helper itself was not changed.
- `actionlint -config-file .github/actionlint.yaml -shellcheck= -pyflakes= .github/workflows/audit-dashboard.yml`:
  **passed**, retaining the repository's existing scoped `concurrency.queue`
  exemption.
- `python3 tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json --verify`:
  **exit 0**; the unchanged baseline reports one stale
  `daily-miracle-scan` entry. This patch adds no failure masking or baseline entries.
- Independent read-only review found no significant issue and verified the
  original FTP condition verbatim before PR creation.

### CI follow-up: preserve the stronger deployment-test contract

The first PR CI run, [48310034766](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48310034766),
identified two existing assertions in `tools/tests/test_audit_deploy_per_target.py`
that required the old stamp-only, `!= 'failure'` condition. Its Python 3.11
leg reported **2 failed, 10,403 passed**. These assertions needed to change
with the intended workflow contract; the deployment guard was not weakened
to satisfy them.

- Preserve the assertion that `always()` is first and that no Git push outcome
  gates FTP. Require exactly the three successful final content-check outcomes.
- Require recording-stamp **success**, excluding skipped and failed checks.
- `python3 -m pytest -q tools/tests/test_audit_deploy_per_target.py tests/test_anti_overfit_gate_2026_11_20.py`:
  reproduced **2 failed, 22 passed** before updating the contract tests.
- `python3 -m pytest -q tools/tests/test_audit_deploy_per_target.py tests/test_anti_overfit_gate_2026_11_20.py tests/test_workflow_lint_gate.py tests/test_push_with_cadence_backoff.py`:
  **48 passed**, with the same 10 third-party warnings and subprocess-only Git
  environment isolation described above.

No local dashboard generation, database sync, scanner or FTP deployment was
executed. GitHub CI and production-run verification are tracked separately;
local tests alone do not establish that the fix is deployed.
