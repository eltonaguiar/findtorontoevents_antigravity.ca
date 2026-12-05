# Five gitlinks with no `.gitmodules`, and a digest issue that duplicates itself

Found while reviewing issues #1389 / #1439: the digest's "cause" lines kept naming a git failure
unrelated to the workflow that reported it.

## 1. `fatal: no submodule mapping found in .gitmodules for path '…'`

**What was broken.** `origin/main` carried five entries with mode `160000` (a gitlink, i.e. a
submodule pointer) and **no `.gitmodules` file at all**:

| Path | What is actually on disk there |
|---|---|
| `.kb/harvest-merge` | a **worktree of this same repo** (`.git` file → `.git/worktrees/harvest-merge`) |
| `GTA5TORONTOTRACKER` | a clone of `eltonaguiar/GTA5TORONTOTRACKER` |
| `ml_predict/priorart/edge-ml-research` | a clone of `eltonaguiar/edge-ml-research` |
| `ml_predict/priorart/edge-ml-research_gx10` | a clone of `eltonaguiar/edge-ml-research_gx10` |
| `scratch/repo_clone` | a clone of `eltonaguiar/antigravity_review_Nov192026` |

A gitlink with no mapping is not a submodule — it is a pointer nothing can resolve. Any
submodule-aware git command then aborts repo-wide:

```
$ git submodule status
fatal: no submodule mapping found in .gitmodules for path '.kb/harvest-merge'
```

That is what broke `git stash` inside `.github/scripts/safe_commit_push.sh`, so every workflow
that commits through the helper (GHA Workflow Census, Forward Benchmark Ledger Refresh, and the
`test (3.11)`/`test (3.12)` jobs that touch git) failed with a message that pointed at
`.gitmodules` rather than at the workflow. `.kb/harvest-merge` was added by
`888fb6531653 ("merge main into strategy-exploration-round2")` — a `git add -A` in a tree that
contained a worktree.

**What changed.** All five gitlinks removed from the index (`git rm --cached`, so the working
directories are untouched and every agent's local clone survives) and their paths added to
`.gitignore` with an explanation. If one of them is ever genuinely meant to be a submodule it
needs a `.gitmodules` entry **and** a commit that exists in that remote; the current state has
neither.

## 2. The digest issue duplicates itself when its own list call fails

**What was broken.** `gha-failure-digest.yml` edits one issue in place, keyed by exact title:

```bash
OPEN_NUM=$(gh issue list … | python3 -c "…next((i['number'] for i … if i['title']==TITLE)…)")
if [ -n "$OPEN_NUM" ]; then gh issue edit …; else gh issue create …; fi
```

If `gh issue list` fails transiently (secondary rate limit — this repo runs 250 workflows an
hour), the pipeline yields an empty string, which is indistinguishable from "there is no open
digest", and the step **creates a second issue**. That is how #1439 appeared while #1389 was
still open and being edited. `set -uo pipefail` was already in force, so the failure was
visible; nothing consumed it.

**What changed.** The assignment is now guarded: a failed list emits a `::warning::` and exits 0
without posting, so the next successful run edits the existing issue instead of forking a new
one.

## How it was verified

- `git ls-files -s | awk '$1=="160000"'` → empty (no gitlinks remain in the index).
- `git submodule status` → rc=0, no output (was a fatal error naming `.kb/harvest-merge`).
- `git stash list` → rc=0 (the operation `safe_commit_push.sh` depends on).
- Each directory still exists on disk (`GTA5TORONTOTRACKER`, `scratch/repo_clone`,
  `.kb/harvest-merge` all present), so no local work was deleted.
- `actionlint -no-color -shellcheck= .github/workflows/*.yml` → exit 0.

The CI-side effect is proved by the next `GHA Workflow Census` / `CI Tests` run on main, not by
these local checks.
