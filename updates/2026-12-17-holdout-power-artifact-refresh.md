# 2026-12-17 — Refresh stale holdout-power artifact (CI shard 2/3 red)

## What was broken
`CI Tests` (run 50051952394, shard 2/3 on 3.11 and 3.12) failed on
`tests/test_holdout_power.py::test_committed_holdout_power_artifact_is_current`:
`AssertionError: artifact is 8 days old (limit 7); run python3 tools/holdout_power_report.py`.
The committed `docs/review_2026-12-08/holdout_power_gate.json` was older than the 7-day
freshness limit the test enforces, which also turned the `coverage ratchet (gating)` job red
downstream ("a test shard did not pass").

## What changed
Regenerated the artifact from the current registry:
`python3 tools/holdout_power_report.py` → rewrites
`docs/review_2026-12-08/holdout_power_gate.{json,md}`.
Gate verdicts unchanged (C1 XS-MOM-7 FAIL, C2 TSMOM-200 FAIL, C3 SPY-DIP-5D UNDERPOWERED;
`sizing=False` everywhere) — only the generation timestamp moved.

## How it was verified
In a clean worktree off `origin/main` (ec851ad8ee04):
`python3 -m pytest tests/test_holdout_power.py::test_committed_holdout_power_artifact_is_current -x -q`
→ `1 passed` (it failed before the regeneration).
