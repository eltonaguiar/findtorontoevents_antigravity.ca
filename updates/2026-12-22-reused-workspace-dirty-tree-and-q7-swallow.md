# 2026-12-22 — The "workspace class" is a dirty reused tree, not sparse checkout

## Evidence (from the actual logs, read without the GitHub API)

`DB Sync: findtorontoevents.ca torontoevent.net`, run 50748305919, job 156684581233:

```
[command]/usr/bin/git sparse-checkout disable
[command]/usr/bin/git checkout --progress --force -B main refs/remotes/origin/main
##[error]error: Path 'genome/results/revival_summary_20261221_103429.json' not uptodate; will not remove from working tree.
##[error]error: Path 'gha_logs/2026-12-21/50747110824.no_logs.json' not uptodate; will not remove from working tree.
... 164 distinct paths
```

`Forex Smart Picks Scanner`, run 50819517690: the same five-line shape, 6 distinct paths.

## What that means

The failure happens **inside actions/checkout's own "Checking out the ref" phase**, before any
step of ours runs. Git refuses to overwrite or delete tracked files that are locally modified in
the workspace (`Path '...' not uptodate`). That is a *dirty, reused working tree*: previous runs
in the same workspace left generated-but-tracked artifacts (genome/results, gha_logs, hindsight
evaluations, incubator scans) modified, and the next run's forced checkout declines to discard
them.

So "sparse checkout" was at best a contributing detail: the run disables sparse checkout one line
earlier and still fails. The mechanism is dirty files in a shared workspace, which is why the
class survives a checkout-config change.

`runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}` is the reason it is shared at all —
the repo variable points at a self-hosted label, so consecutive runs land in the same directory.

## Fix applied (canary, 2 workflows)

A step **before** `uses: actions/checkout` resets the tree:

```yaml
- name: Reset reused runner workspace
  shell: bash
  continue-on-error: true
  run: |
    if [ -n "${GITHUB_WORKSPACE:-}" ] && [ -d "$GITHUB_WORKSPACE/.git" ]; then
      cd "$GITHUB_WORKSPACE"
      git reset --hard -q
      git clean -ffdxq
      if [ "$(git config --local --bool core.sparseCheckout 2>/dev/null)" = "true" ]; then
        git sparse-checkout disable
      fi
    fi
```

On a fresh hosted runner there is no `.git` yet, so it is a no-op; `continue-on-error` keeps it
from becoming a new failure mode. Landed in `db-sync-to-mirror.yml` and `forex-smart-picks.yml`
first, so the next scheduled run of each is a clean test of the hypothesis before the other
workspace-class workflows get the same step.

**Falsifiable prediction:** if these two jobs still fail at checkout with `not uptodate` after
this change, the dirty-tree explanation is wrong and the remaining cause is the runner
environment itself.

## Second fix: Q7 genuinely still failing

`gha-quality-framework` run 50936063037 reported:

```
--check (baseline): 1 NEW blocking violation(s) of 1 total
  NEW Q7 [torontoevent.net] Deploy Rise of the Claw: gate-shaped step swallows failure: Assert required files are present
```

The step does `exit 1` (line 92), so it is gate-shaped — but lines 88-89 masked commands:

```
sw=$(git ls-files -v | grep -c '^S') || sw=0
entries=$(git ls-files | wc -l) || entries=0
```

`grep -c` exits 1 on zero matches and `wc -l` exits 1 on empty input, so the masks were the
swallow Q7 named. Replaced with `awk` forms that always exit 0 and need no mask:

```
sw=$(git ls-files -v | awk '/^S/{n++} END{print n+0}')
entries=$(git ls-files | awk 'END{print NR+0}')
```

This is the residual violation behind the empty 53-byte baseline, so the gate should go quiet on
the next run rather than being baselined away.
