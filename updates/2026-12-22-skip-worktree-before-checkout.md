# Clear stale skip-worktree bits before `actions/checkout`

## What was broken

`db-sync-to-mirror.yml` failed on the gx10 self-hosted runner (run `50748305919`,
2026-12-21T12:11Z) inside its **own** checkout step:

```
[command]/usr/bin/git checkout --progress --force -B main refs/remotes/origin/main
##[error]error: Path 'genome/results/revival_summary_20261221_103429.json' not uptodate; will not remove from working tree.
##[error]error: Path 'gha_logs/2026-12-21/50747110824.no_logs.json' not uptodate; will not remove from working tree.
   ... 20+ paths ...
```

Failing step was `#4 Deploy export runner to findtorontoevents.ca` reporting the error, but the abort
happened in step 1. `git checkout --force` refuses to *remove* a path that is marked
`skip-worktree` and modified locally, because it cannot tell whether the local change is the user's.

## Why the existing recovery action cannot fix it

`.github/actions/recover-workspace` already clears skip-worktree bits, but it is a **composite
action placed after checkout**. Composite steps run in sequence inside the job, so the action only
executes once `actions/checkout` has already succeeded — and checkout is the step that aborts.
Its own comment describes the symptom it is trying to repair, which is the same message above, so
the diagnosis was right and the ordering was wrong.

## What changed

An inline `shell: bash` step, **before** `Checkout repository`, in `db-sync-to-mirror.yml`:

```yaml
- name: Clear stale skip-worktree bits before checkout
  shell: bash
  run: |
    set -uo pipefail
    cd "${GITHUB_WORKSPACE:-$PWD}" 2>/dev/null || exit 0
    [ -d .git ] || { echo "no .git yet (fresh workspace); nothing to clear"; exit 0; }
    n=$(git ls-files -v 2>/dev/null | grep -c '^S' || true)
    if [ "${n:-0}" -gt 0 ]; then
      echo "::warning::clearing $n stale skip-worktree path(s) before checkout"
      git ls-files -v | awk '$1=="S"{$1="";sub(/^ /,"");print}' | tr '\n' '\0' \
        | xargs -0 -r -- git update-index --no-skip-worktree \
        || echo "::warning::could not clear every skip-worktree bit"
    fi
    git checkout --force -- . 2>/dev/null || true
```

It must be inline: a composite action cannot run before checkout in the same job.

## How it was verified

Reproduced the exact failure class in a scratch repo:

1. commit a file, mark it `--skip-worktree`, modify it on disk, then check out a commit that does
   not contain it:
   `error: Entry 'gha_logs.json' not uptodate. Cannot merge.` — the real symptom.
2. run the new step's snippet first, then repeat the same checkout: it succeeds and the file is
   removed (`ls: cannot access 'gha_logs.json'`).
3. `git ls-files -v | grep -c '^S'` goes 2 → 0 after the snippet.

Also verified: the workflow still parses as YAML, `runs-on` and `timeout-minutes: 45` unchanged,
13 steps, and the new step is first. CRLF preserved, zero bare LF bytes.

## Risk

The step is a no-op when `.git` is absent (a fresh hosted runner) and when no `S` flags exist. It
only touches the index flag and restores tracked files; it never touches untracked files, so it
cannot delete a previous job's artifacts that are not in git.
