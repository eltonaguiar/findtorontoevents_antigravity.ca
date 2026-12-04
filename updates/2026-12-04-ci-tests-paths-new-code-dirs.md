# CI Tests: new top-level code dirs were invisible to the gate

**Date:** 2026-12-04
**File:** `.github/workflows/ci-tests.yml` (+22 lines, no removals)
**Branch:** `buffy/ci-paths-new-code-dirs`

## What was broken

PR #1380 (73 files, +24,561, all additions) has **never run a single workflow**:

```
gh api repos/.../actions/runs?head_sha=1ae5149a65dd --jq .total_count
0
```

That is not "checks not registered yet" — #1386 and #1387, opened minutes
earlier, both show their runs immediately. #1380 has genuinely zero.

Cause: `ci-tests.yml` gates on an explicit path list, and that list covers only
`paper_trading/`, `alpha_engine/`, `audit_trail/`, `tests/`, `tools/` and a few
named files. `trading_scan/` — the directory #1380 adds 19 scripts into — is not
in it, so GitHub never schedules the suite. #1384's `copy_trader_intel/`
(76 tracked `.py`) is invisible for the same reason.

This is the gate-hole the file's own comment was written to prevent, one layer
down: the comment says the paths must be `*.py`-only because the scanners commit
`**/data/*.json` hourly and a dir-wide glob re-triggered the suite every few
minutes until one run cancelled the next. That rule is right — the list just
stopped being updated when new top-level code dirs appeared.

## What changed

Added to **both** `push.paths` and `pull_request.paths` (they are mirrored, and
stay mirrored):

```yaml
- 'trading_scan/*.py'
- 'trading_scan/**/*.py'
- 'copy_trader_intel/*.py'
- 'copy_trader_intel/**/*.py'
```

`*.py` only, never `trading_scan/**`: both directories still commit data JSON
hourly, which is exactly the failure the existing comment documents.

## Scope: two dirs, deliberately not all of them

`git ls-files '*.py'` shows 23+ top-level directories with tracked Python
(`incubator` 690, `baby_strategies` 230, `scripts` 112, `genome` 99,
`ml_crypto_predictor` 72, `ml_battleground` 71, `verified_strategies` 55,
`final_2026_11_14` 52, `predictions` 47, `KIMI_RISEOFTHECLAW` 46, ...). Adding
all of them is a **gating policy change for every lane** — it decides that pushes
to archive/research trees now run a 747-test matrix. That is the owners'
decision, not a bug fix, so it is not in this PR.

The two added here are the ones where **live code is currently landing in open
PRs with no gate at all**: that is a bug.

## How it was verified

```
python3 -c "import yaml; ..."     # on: parses; push paths 20 == pr paths 20 (mirrored)
grep -c "trading_scan/*.py|copy_trader_intel/*.py"   -> 4 (two globs x two blocks)
actionlint .github/workflows/ci-tests.yml            -> SC2086 at line 243
actionlint /tmp/ci-main.yml  (origin/main copy)       -> SC2086 at line 221
```

The SC2086 is **pre-existing on main** (same finding, shifted down by the 22
added lines), so this change introduces no new lint. No directory-wide glob was
added; `push.paths` and `pull_request.paths` were confirmed identical after the
edit.

## What it does not fix

Adding a path only makes the existing suite run for those dirs. `tests/` still
contains no tests for `trading_scan/` or `copy_trader_intel/`, so on its own this
PR gates their syntax/imports, not their behaviour. A real test for
`trading_scan/` is a separate piece of work, and until it exists the honest
description of this change is "the gate is reachable again", not "the gate now
covers it".
