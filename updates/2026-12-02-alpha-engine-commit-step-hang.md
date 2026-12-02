# Alpha Engine "Commit results" step hung on its own unbounded git pulls

**Date:** 2026-12-02
**Scope:** `.github/workflows/alpha-engine-live.yml` (CI only — no strategy, pick or scoring logic touched)
**Commit:** `3d95cb397f1d` (cherry-pick of `c4b881dbc02c`, branch `buffy/alpha-engine-bounded-pulls-20261202`)

## What was broken

The alpha-engine-live run at 20:06Z failed in "Commit results" while main was being
written by another workflow. The step had already committed 48 files; the failure was
attributed at first to `.github/scripts/safe_push.sh` exhausting its retries.

It was not. The workflow's **own** push loop was unbounded:

```bash
for i in 1 2 3; do
  if git pull --rebase origin main 2>/dev/null; then
    bash .github/scripts/safe_push.sh && break
  else
    git pull origin main --no-rebase -X ours 2>/dev/null || true
    bash .github/scripts/safe_push.sh && break
  fi
done
```

Neither `git pull` had a timeout. When the merge fallback hung, the job's
`timeout-minutes: 30` killed the step — `safe_push.sh` never got to enforce its
`SAFE_PUSH_BUDGET_SEC` (270 s) because control never returned to it.

An earlier attempt to fix this by giving `safe_push.sh` a time budget was reverted:
main already carried `SAFE_PUSH_BUDGET_SEC` since commit `c52606127b4e` (04:25Z), and
the stale-based rewrite would have dropped `TARGET_BRANCH`, `--autostash` and the
mass-delete guard from that script.

## What changed

- Both pulls in the loop are capped with `timeout 90`.
- The loop is 2 passes instead of 3.
- `SAFE_PUSH_BUDGET_SEC` is pinned to 180 for this step so the whole loop's worst case
  (2 × (90 + 90 + 180) ≈ 12 min) fits inside `timeout-minutes: 30`.
- The failure message now says "Rebase failed or timed out".

## Verification

- `git diff origin/main..HEAD` is this one hunk; nothing else in the branch.
- `grep` confirms no unbounded `git pull` remains in the commit step and that
  `for i in 1 2` / `timeout 90` are in place.
- Workflow YAML parses (`python3 -c "import yaml; yaml.safe_load(...)"`).
- Not yet verified in a live run: this needs a real alpha-engine-live cycle after merge.
  Watch the next scheduled run's "Commit results" step for a green push or a bounded
  failure (exit 124 from `timeout`) instead of a 30-minute kill.
