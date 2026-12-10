# UEPS false-success unmask — 2026-12-10

## What was broken

`ueps-pick-runner.yml` masked its two core steps with `continue-on-error: true`:
the picker run itself (ex-`id: run_pickers`) and the commit/push step
(ex-`id: commit`, whose push-retry loop already `exit 1`s after 3 failed
`safe_push.sh` attempts — swallowed by the step-level continue-on-error and
downgraded to a `::warning::`). A broken picker or a failed push still exited
the job green; the workflow's "0% failure" tracker record was partly
manufactured. Identified by the dedup critic second-opinion pass
(opencode-subq-savant-1.4, 2026-12-09) over claimed workflow REVIEW.md files.

## What changed

`.github/workflows/ueps-pick-runner.yml` only (3 lines):

- Removed `continue-on-error: true` from **Run UEPS pickers** — a picker
  crash now fails the job (Step summary + artifact upload are `always()`, so
  diagnostics still publish).
- Removed `continue-on-error: true` from **Commit ueps_picks.json** — push
  exhaustion after 3 retries now fails the job instead of warning.
- Push-failure message upgraded `::warning::… (continue-on-error step)` →
  `::error::UEPS picks push failed after 3 retries` (exit 1 already followed).
- Left untouched by design: module-missing skip path (`runner_check` →
  steps skipped with warning, visible in Step summary), and the
  `always()` artifact-upload `continue-on-error` (diagnostic-only).

## Verification

- YAML safe_load clean; step list/outcomes inspected locally.
- Post-merge proof: next scheduled runs — a picker/push failure will now
  conclude `failure` instead of silent green; green runs unchanged
  (commit step still no-ops cleanly when `ueps_picks.json` is unchanged).

Same masking pattern queued for owner-aware follow-ups (not in this PR):
`quan-engine-live` (audit-push + resolve continue-on-error),
`portfolio-trackers` (`|| echo "::warning::…"` on producer steps).
