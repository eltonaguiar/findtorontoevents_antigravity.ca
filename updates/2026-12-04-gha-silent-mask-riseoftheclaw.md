# Silent masks, first slice: the Rise of the Claw deploy could not fail

Part of the #1389 audit's item 2 ("silent failures": `continue-on-error`, `|| true`
on critical steps, unfailable gates). Scope here is deliberately **one** workflow
and only its critical masks — a blanket "remove every `|| true`" would break the
deploy, because most of them are legitimate.

## The ranked catalog (measured, not estimated)

Repo-wide, non-comment occurrences: **746 `|| true` + 308 `continue-on-error`** across
416 workflow files; 203 files have at least one `|| true`.

| Workflow | `\|\| true` | `continue-on-error` | Classification |
|---|---|---|---|
| `deploy-riseoftheclaw.yml` | **106** | 0 | **~100 cosmetic, 2 critical** — this PR takes the critical ones |
| `sports-betting-refresh.yml` | 22 | 42 | not yet classified |
| `audit-dashboard.yml` | 18 | 37 | not yet classified |

Why 106 is misleading: lines 257–608 are `cp <optional dashboard asset> _site/... 2>/dev/null || true`
in *Prepare deployment directory*. Those asset families genuinely may not exist
(genome/arena/battleground dashboards come and go), and failing the deploy over a
missing optional page would be worse. They stay.

The two that matter:

## Critical mask 1 — the scanner-data push

```bash
for i in 1 2 3; do
  bash .github/scripts/safe_push.sh && break
  echo "Push attempt $i failed, retrying in 10s..."
  sleep 10
done
```

`safe_push.sh` already retries internally (8 attempts, backoff, budget) and exits 1
when it gives up. The outer loop then ended on a plain `done`, so **three failed
pushes were swallowed, the step exited 0**, and the `Deploy to GitHub Pages` step
below it published the *previous* run's data — a green run serving stale prices.

Now: `PUSHED` flag, `::warning` per retry, and `::error` + `exit 1` when no push
landed, naming the stale-data consequence.

## Critical mask 2 — the audit-trail push

`run: python KIMI_RISEOFTHECLAW/audit_push.py 2>&1 || echo "... (non-fatal)"`
— a DB write failure produced no annotation at all. Still non-fatal by design (the
deploy continues), but now an `::warning::` that shows in the run summary.

## Verification

- `yaml.safe_load` parses the workflow (17 steps).
- `tests/test_deploy_riseoftheclaw_push_mask.py` — **4 passed**. It extracts the
  step's `run:` script from the YAML (never a copy), runs it under `bash -e` in a
  throwaway git repo with a stubbed `safe_push.sh` and a no-op `sleep` on `PATH`:
  - stub exits 1 → step exits **non-zero**, prints `::error::`, says `STALE`, and
    reports all three attempts (this is the regression: it used to exit 0);
  - stub exits 0 → step exits 0 and the commit message is `Scanner data update …`;
  - the `|| echo "... (non-fatal)"` form is gone and the `::warning::` is present.
- The repo's own `lint-masking` check also gates this PR.

## Not done here (next slices)

- `sports-betting-refresh.yml` (22 `|| true`, 42 `continue-on-error`) and
  `audit-dashboard.yml` (18 / 37) still need classification before edits — the
  same treatment would be wrong for both without knowing which are payload steps.
- The outer 3× loop around an 8-attempt `safe_push.sh` can burn up to 24 push
  attempts in one step. It is now loud, not silent, but the redundancy is worth a
  separate look alongside the commit-contention bucket.
