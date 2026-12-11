# Bounded checkout depth on four workflows that never read git history

**Date:** 2026-12-10
**Change:** PR #1853 (merged to main this session)

## What was wrong

Four workflows requested a full-history checkout (`fetch-depth: 0`) on a repository whose
history is ~3.7 GiB, while no step in any of them reads history. A full checkout costs
wall-clock time on every run, and these workflows run daily or more often.

Affected:

| Workflow | New depth | Why it is safe |
|---|---|---|
| `.github/workflows/secret-scan.yml` (non-PR job) | `100` | `gitleaks git` walks only the last 30 non-merge commits (`-n 30 --no-merges`); the tree scan reads the working tree, which checkout materialises at any depth |
| `.github/workflows/swing_screener_daily.yml` | `1` | no `git log/diff/merge-base/tag/blame/describe/rev-list` anywhere |
| `.github/workflows/ueps_smoke_tests.yml` | `1` | same |
| `.github/workflows/value_resolver_quarterly.yml` | `1` | same |

## Measured cost

`swing_screener_daily` run [48322773466](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/48322773466) (schedule, success):
**Checkout = 2.00 min** at `fetch-depth: 0`. That is before the job does any work.

## What was checked, and what could not be

- Static: `git log`/`diff`/`merge-base`/`tag`/`blame`/`describe`/`rev-list` — none present in
  the four files. Only `filter: blob:none` remains, which is orthogonal to depth.
- Post-merge: `swing_screener_daily.yml` on main now has `fetch-depth: 1` and no
  `fetch-depth: 0`; the other three verified by content check.
- **Not checked by CI, and it cannot be:** a PR whose diff is only `.github/workflows/**`
  triggers none of the gated workflows, so PR #1853 showed *0 runs on its branch* and 0
  checks. The change was merged on static verification plus a post-merge content check.
  If a workflow fails for a missing-history reason on its next scheduled run, the fix is a
  one-line revert of that file.

## Deliberately left alone

- `secret-scan.yml`'s **PR diff** job keeps `fetch-depth: 0` — `gitleaks` needs the base..head
  range to diff a pull request.
- `value_screener_weekly.yml` keeps `fetch-depth: 0` because
  `tests/test_ueps_workflow_yaml.py` asserts it ("UEPS workflow invariant").
- The remaining ~34 workflows with `fetch-depth: 0` each use real history
  (`git rev-parse HEAD~1`, `git merge-base`, `git diff BASE..HEAD`, `git log`) in a gate.
