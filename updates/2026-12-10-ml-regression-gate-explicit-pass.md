# ml-model-autotraining: a missing regression verdict counted as a pass

**Date:** 2026-12-10

## Defect

The commit step was gated on

```yaml
steps.regression_gate.outputs.regression_passed != 'false'
```

The gate step writes exactly one of `true` / `false` — but this condition also accepts an **empty** output. That state is reachable: if the
gate step is skipped, killed, or dies before it writes `$GITHUB_OUTPUT` (its own `run:` ends with `exit 0` so a crash is invisible), the
output is empty, `'' != 'false'` is true, and the trained model is committed with **no regression check having run**.

A gate whose absence reads as a pass is not a gate. This is the same class of false success as the discarded exit status
(`cmd | tee` returning tee's status) and the `::warning::`-only "Fail if gate failed" step.

## Fix

```yaml
steps.regression_gate.outputs.regression_passed == 'true'
```

An explicit verdict is now required to commit. Worst case is a skipped model commit, which is observable in the run summary; the previous
behaviour silently shipped an unvalidated model.

Verified: both the gate step and this commit step carry the same `needs_training == 'true'` condition, so the gate cannot be skipped while the
commit step runs. YAML parses, one job.

## Retraction

While auditing gate-named steps I flagged `pick-data-quality-gate.yml` as a decorative gate (`python … | tee` reporting tee's status). I read a
**stale local working copy**; on `origin/main` that file is already fixed — `set -o pipefail`, `|| rc=$?`, a crash-vs-verdict check, and a
`PICK_QUALITY_ENFORCE` opt-in. That finding is withdrawn. Reading a local checkout instead of `origin/main:path` is how I got it wrong.
