# Wire `recover-workspace` into the two gx10 deploy workflows that died on missing tracked files

## What was broken

Five runs on 2026-12-21 failed on the self-hosted gx10 pool with a file that exists on main:

| workflow | runs | error |
|---|---|---|
| `deploy-competition-to-site.yml` | `50928820570` (23:48), `50926015504` (23:32), `50916804590` (22:40) | `python3: can't open file '.../tools/bootstrap_claudes_test_state.py': [Errno 2] No such file or directory` |
| `torontoevent-deploy-riseoftheclaw.yml` | `50929269625` (23:51), `50924421244` (23:23) | `python: can't open file '.../KIMI_RISEOFTHECLAW/live_scanner.py': [Errno 2] No such file or directory` |

Both files are present on main (`1,910` and `449,228` bytes). Runner name on all five,
from the jobs API: `gx10-arm64-linux`. So the file is in the repository and absent from the
**runner's working copy** — the signature of a stale self-hosted workspace, where
skip-worktree bits left in the index by an earlier job make `git clean` and `reset --hard`
skip those paths.

## Reproduced

In a throwaway repository, with the skip-worktree bit set and the file deleted:

```
git reset --hard HEAD   -> file STILL ABSENT        (the state-1 claim in the composite)
```

Applying the composite's sequence — clear the bit with
`git update-index --no-skip-worktree`, then `git checkout --force HEAD -- <path>` — restores it.
A clean workspace takes none of those branches and exits 0, so the step is a no-op on the common path.

## What changed

Both workflows gain one step immediately after `actions/checkout@v7`:

```yaml
      - name: Recover stale runner workspace
        uses: ./.github/actions/recover-workspace
        with:
          required-files: <the paths each job needs>
```

30 insertions, 0 deletions; both files keep their existing LF endings and their YAML parses.
The composite already repairs and then fails closed naming the missing path, which is the
behaviour the earlier pre-check-only proposal would have provided, plus the repair.

## Why not a pre-check step

`torontoevent-deploy-riseoftheclaw.yml` already has an `Assert required files are present`
step naming the same three paths. Adding another check would have named the same gap twice
without fixing it. On `deploy-competition-to-site.yml` a check alone would have reported the
file and still failed the deploy.

## Defect found by peer review, and fixed

The first version of this change inserted the new step **between** `uses: actions/checkout@v7`
and that step's own `with: fetch-depth: 1`, which left the checkout with no inputs and gave the
new step two `with:` keys at the same indent. A duplicate mapping key makes GitHub reject the
workflow file, so `torontoevent-deploy-riseoftheclaw.yml` would have failed to load on every
trigger, and the repo's own lint gate would have gone red:

```
actionlint -no-color -shellcheck= -pyflakes= .github/workflows/torontoevent-deploy-riseoftheclaw.yml
.github/workflows/torontoevent-deploy-riseoftheclaw.yml:51:9: key "with" is duplicated in element
of "steps" section. previously defined at line:49,col:9 [syntax-check]
```

Reproduced with the installed `actionlint` before fixing, and the whole-workflow run after the
fix reports no `syntax-check` or duplicate-key finding in any of the 429 workflows.
`fetch-depth: 1` is back on the checkout step and the new step has exactly one `with:`.

Worth recording that PyYAML **accepts** the duplicate silently, so a YAML-parse check alone did
not catch this — only actionlint did. `deploy-competition-to-site.yml` was never affected: its
checkout carries no `with:` block on main, so nothing could be orphaned.

## Verification

- `actionlint -no-color -shellcheck= -pyflakes=` is clean on both files and reports no
  duplicate-key finding anywhere in `.github/workflows/*.yml`.
- YAML parses for both files; the repair step is at step index 1, directly after checkout, and
  `deploy-competition-to-site.yml` still has no checkout `with:` while
  `torontoevent-deploy-riseoftheclaw.yml` keeps `{'fetch-depth': 1}` on the checkout step.
- `git diff --stat` shows only insertions, so no line-ending rewrite.
- The composite's parsers were checked against real output: `git ls-files -z -v` emits
  `S<space>path\0`, so `entry:0:1` is the flag and `entry:2` is the path; `cut -z -c3-`
  strips the same two characters.
- Clean-workspace run of the composite's logic: state 2 not triggered, no stale paths, no
  missing paths, required-files check passes, exit 0.

## Not verified

- **The step has not run on a gx10 runner.** It is written for stale skip-worktree flags;
  nobody has shown that was the runner's state in those five runs. If the cause is different
  the step will not restore the file and will fail naming it — a louder failure, not a fix.
- `torontoevent-deploy-riseoftheclaw.yml` selects its runner with
  `vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest'`, so it may run on ubuntu-latest, where this
  state is unlikely. The step is harmless there but proves nothing.
- The eight newest runs of both workflows succeeded, so this is not a live outage.

## Adoption context

`.github/actions/recover-workspace` is referenced by only **4** workflows on main
(`backtest-and-deploy`, `db-sync-to-mirror`, `genome-daily-pipeline`,
`rapid-validation-CLAUDECODE_Feb152026`). Neither of the two changed here used it.
