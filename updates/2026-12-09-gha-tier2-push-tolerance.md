# GHA Tier-2 fixes (push tolerance, commit headroom, goldmine caps, backup-verify re-register) — 2026-12-09

## What was broken / fragile

Follow-ups from the 2026-12-09 scheduled-workflow deep dive
(`reports/deep_dive_top10_2026-12-09.md` in the review workspace),
each verified against the workflow YAML on `origin/main`:

- `qa-market-validation.yml`: the gate steps set the verdict, but the
  post-validation artifact commit (`safe_commit_push.sh`,
  `MAX_TOTAL_SECONDS=300`, no error tolerance) could fail the whole job
  on push contention — masking an otherwise honest gate result
  (runs 48239164655-class). Dec window: 11.11% fail, 241.9 wasted min.
- `alpha-engine-live.yml`: "Commit results" step capped at
  `timeout-minutes: 30` while the job allows 90m for scan+sync; the
  commit step had timed out on storm-commit rebases
  (runs 47052978642, 46942669659).
- `goldmine-tracker.yml` + `torontoevent-goldmine-tracker.yml`: job
  `timeout-minutes: 5` with `cancel-in-progress: true` — sweep timeout
  signatures 4/24 runs each; a slow archive endpoint cancels or kills
  the run instead of queueing.
- `backup-verify.yml`: GitHub recorded **0 schedule-event runs ever**
  (`runs?event=schedule` total_count=0, checked 2026-12-09) despite a
  valid monthly cron (`34 6 15 * *`) and workflow state `active`.
  Only `workflow_dispatch` runs exist. The schedule was evidently
  never (re-)registered after the cron was added.

## What changed

- `qa-market-validation.yml`: artifact commit step gets
  `continue-on-error: true` (gate steps still set the job conclusion;
  a contention failure here now warns instead of masking the verdict)
  and `MAX_TOTAL_SECONDS: "300" → "600"`.
- `alpha-engine-live.yml`: "Commit results" `timeout-minutes: 30 → 45`.
- `goldmine-tracker.yml`, `torontoevent-goldmine-tracker.yml`:
  `timeout-minutes: 5 → 15`, `cancel-in-progress: true → false`
  (queue instead of cancel; 3x-daily writers).
- `backup-verify.yml`: comment-only touch documenting the zero-schedule-run
  anomaly so the merge re-registers the workflow. No trigger/job changes.

## Verification

- YAML parse: all 5 edited files load cleanly.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py tests/test_schedule_guard_invariant.py -q -p no:seleniumbase` → 60 passed (same gate set as PR #1779).
- Post-merge watch item: `backup-verify` should produce a `schedule`
  run on the next 15th 06:34 UTC; if not, investigate repo Actions
  schedule settings (documented in the YAML comment).

Spot-checks run alongside (2026-12-09, post-quota-reset):
`ai-leaderboard-freshness` schedule green Dec 7/8/9;
`torontoevent-goldmine-tracker` schedule green Dec 8 18:20Z, Dec 9 00:37Z, 07:26Z.
