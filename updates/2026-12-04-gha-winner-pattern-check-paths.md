# Winner Pattern — Check-for-changes path fix (2026-12-04)

## What was broken
`.github/workflows/winner-pattern-scanner.yml` `Check for changes` ran `git diff` on root-level `precursor_picks.json` / `precursor_history.json` / `active_picks.json`, which do not exist. The Commit step already uses `alpha_engine/data/...`, so the check always reported `changed=true` and forced an unnecessary Commit/pull path (contributing to 10m job timeouts).

## Fix
Align the diff paths with `alpha_engine/data/precursor_picks.json`, `precursor_history.json`, and `active_picks.json`.

## Verification
E2E log review on #1389: cancel 47252084049 was Commit timeout after a successful scanner; later runs 47262501640 / 47266503695 succeeded. See `reports/gha_e2e_vet_winner_pattern_2026-12-04.md`.
