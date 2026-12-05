# provenance-verify was committing `[skip ci]` onto PR branches, voiding their checks

## What was broken

`provenance-verify.yml` anchors the provenance hash-chain head into a git commit
subject and pushes that commit. Its trigger was:

```yaml
  push:
    paths:
      - 'reports/provenance/**'
      - 'tools/provenance_ledger.py'
      ...
```

No `branches:` filter, and the job pushes with `safe_push.sh`, which targets
`GITHUB_REF_NAME` — whatever ref the run was started on.

The `paths:` filter does not keep the job off PR branches. `git rebase
origin/main` republishes main's commits as part of the branch's push range, so
the filter matches whenever the rebase carried a provenance commit. The job then
runs *on the PR branch* and commits there:

```
f46702a13a40 chore(provenance): chain n=0 head=none [skip ci]
  author: github-actions[bot]
  reports/provenance/resolved_status.json | 2 +-
  reports/provenance/status.json          | 2 +-
```

Because that commit is the PR's new head and its subject carries `[skip ci]`,
GitHub starts no workflows for the push. The PR then shows
`no checks reported on the '...' branch`, and its merge state never computes
(`mergeable=UNKNOWN`). A PR in that state cannot be verified or merged on
evidence, even though the code is fine.

Observed on four branches in one afternoon (2026-12-05):

```
47533826477 push branch=fix/gha-ml-okx-history-and-silent-fails-20261205
47534263171 push branch=hermes/restore-missing-hub-harnesses
47534631239 push branch=copilot/hub-audit-d3cc
47533397302 push branch=oos-fanout-2026-12-05
```

The concrete symptom on PR #1474: after rebasing onto main and force-pushing
(12 checks started and 11 passed), the provenance bot added `f46702a1`; the next
`gh pr checks 1474` reported **no checks at all**. Dropping the bot commit and
force-pushing again restored the checks, which is the workaround, not a fix.

## What changed

One line of trigger scope in `.github/workflows/provenance-verify.yml`:

```yaml
  push:
    branches: [main]
    paths:
      ...
```

The anchor is a property of `main`. A branch is not anchored, has no
provenance ledger of its own to protect, and must not receive auto-commits —
especially not ones that disable its CI. `schedule` and `workflow_dispatch` are
unaffected.

## How it was verified

- `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/provenance-verify.yml'))"` — parses.
- `actionlint .github/workflows/provenance-verify.yml` — see PR checks
  (`Workflow lint (actionlint)` is a required check on every PR).
- Trigger reasoning checked against the run list, not assumed: the four branch
  runs above are `event=push` on non-main refs, which the `branches: [main]`
  filter now excludes.
- Post-merge: no new `chore(provenance)` commits appear on feature branches, and
  a rebased PR keeps its checks after force-push.
