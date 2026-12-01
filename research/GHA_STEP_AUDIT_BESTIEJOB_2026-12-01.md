# GitHub Actions audit by step conclusion

Generated 2026-12-01T07:42:24+00:00 · `eltonaguiar/bestiejob` · 13 workflows

## Why this exists

I classified `deploy-riseoftheclaw.yml` as structurally broken from its job verdict. It was green. A job-level `conclusion` hides two failures that matter, and this audit looks for both:

1. **A green job whose real work never ran** — a step guarded by `if: secrets.X != ''` is `skipped` when the secret is missing, and the job still passes. The workflow is a no-op that looks healthy.
2. **A green job that tolerated a failure** — `continue-on-error: true` turns a failing step into a passing job.

## Counts

| class | workflows |
|---|---|
| `GREEN_CLEAN` | 11 |
| `NO_RUNS` | 1 |
| `DEAD` | 1 |

## No run in 14 days (1)

Scheduled but not firing, or the schedule was removed.

| workflow | last run (days ago) |
|---|---|
| `dynamic/pages/pages-build-deployment` | 304.44 |

## Never run (1)

Declared but never executed.

- `.github/workflows/undated-recheck.yml`
