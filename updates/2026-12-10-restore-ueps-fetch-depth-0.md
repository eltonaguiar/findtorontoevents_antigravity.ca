# Reverting my own `fetch-depth` change on three UEPS workflows

**Date:** 2026-12-10

## What broke

`CI Tests` on main failed in `tests/test_ueps_workflow_yaml.py`:

```
FAILED test_workflow_checkout_uses_fetch_depth_0[swing_screener_daily.yml-True]
FAILED test_workflow_checkout_uses_fetch_depth_0[value_resolver_quarterly.yml-True]
FAILED test_workflow_checkout_uses_fetch_depth_0[ueps_smoke_tests.yml-False]
  AssertionError: ... checkout step must use `fetch-depth: 0`
```

That is **my change** — PR #1853 set those three workflows to `fetch-depth: 1`.

## Why the invariant exists

`tests/test_ueps_workflow_yaml.py` requires `fetch-depth: 0` for every workflow in
`UEPS_WORKFLOWS` (`value_screener_weekly`, `swing_screener_daily`, `value_resolver_quarterly`,
`ueps_smoke_tests`), with the documented reason (PR #436):

> Shallow clones force `git fetch --unshallow` (16-18 minutes on this repo's 5GB+ history),
> exhausting the push-retry budget. Full clone is a net win.

These workflows commit and push; their push path unshallows. `fetch-depth: 1` would have cost
16–18 minutes per run and risked the push-retry budget — the opposite of the optimisation I
thought I was making.

## Why my verification missed it

PR #1853's diff touched only `.github/workflows/**`. That triggers **none** of the gated
workflows, so the PR had 0 runs and 0 checks; I merged it on static analysis (grep for
`git log`/`diff`/`merge-base`) and a post-merge content check. The invariant test lives in
`CI Tests`, which only runs on push — so the first signal was main going red afterwards.

**Lesson (recorded in the `gha-workflow-audit` skill):** before merging a workflow-only change,
run the repo's workflow-invariant tests locally (`pytest tests/test_*workflow*.py`), because CI
structurally cannot run on that PR.

## Change

Restored, for `swing_screener_daily.yml`, `ueps_smoke_tests.yml`, `value_resolver_quarterly.yml`:

```yaml
          fetch-depth: 0
          filter: blob:none
```

plus their original comment lines. `secret-scan.yml` keeps `fetch-depth: 100` for its non-PR job:
it is **not** in `UEPS_WORKFLOWS`, and that job was verified green in CI (run 48472823539, 1.90 min,
checkout 1.10 min, both scans executed).

## Verification

```
$ pytest tests/test_ueps_workflow_yaml.py -q
37 passed
```
