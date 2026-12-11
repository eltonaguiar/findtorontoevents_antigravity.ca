# Quan + Portfolio false-success unmask — 2026-12-10

## What was broken

Two claimed workflows masked their core producer steps (dedup critic pass,
opencode-subq-savant-1.4, 2026-12-09; same pattern class as the ueps unmask):

- `quan-engine-live.yml`: **Push picks to audit trail** (`audit_push.py`) and
  **Resolve TP/SL outcomes** (`outcome_resolver.py`) both carried
  `continue-on-error: true` — DB-write/resolution failures were invisible in
  the conclusion (the later `--require-mysql` verify step only detects stale
  runs, not masked failures).
- `portfolio-trackers.yml`: both producer steps swallowed failures with
  `|| echo "::warning::… failed"` — a crashed tracker still exited green and
  the commit step proceeded.

## What changed

- quan-engine-live: removed both `continue-on-error: true` lines; added
  `if: ${{ !cancelled() }}` to **Commit results** so scanner JSON still
  commits after a downstream failure while the job conclusion stays red.
  Verify step keeps default success() gating. Benign `git add … || true`
  guards and diagnostic echoes preserved.
- portfolio-trackers: bare producer commands (removed both `|| echo`
  swallows); added `if: ${{ !cancelled() }}` to **Run Theory Portfolios** so
  one producer's failure doesn't block the other. Sidecar + commit keep
  default gating (no stale-checkout commits on failure). The dead
  `git add -f theory_tracker.json || true` staging line is flagged in the
  PR/commit notes but left untouched here to keep the change minimal.

## Verification

- YAML safe_load clean on both files; step outcomes inspected locally.
- Post-merge proof: next hourly runs — masked failures will now conclude
  `failure` (intended); green path unchanged (no-change commits still exit
  inside the steps when producers exit 0 with no diff).
