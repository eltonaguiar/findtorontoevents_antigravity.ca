# recover-workspace must clear core.sparseCheckout, not just skip-worktree

## What was wrong (and what I had missed)

`#2545` added a pre-checkout step that clears stale `skip-worktree` bits. That is real,
but incomplete. The arena.ai agent reached the deeper half first: a job that runs
`actions/checkout` with `sparse-checkout:` leaves **two** pieces of state behind on a
reused self-hosted runner.

1. `skip-worktree` bits in the index.
2. `core.sparseCheckout=true` (plus `core.sparseCheckoutCone` and
   `.git/info/sparse-checkout`) in `.git/config`.

A **later** job on the same runner that asks for a normal full checkout clears neither.
Its checkout exits 0, produces no annotation, and the tree is quietly short of every
file the earlier sparse job excluded. That is how a run reports `python: can't open file
'.../tools/build_clean_ledger_v2.py'` for a file that is 25,851 bytes at HEAD, and how
`signal_aggregator/data/buy_now_report.txt` goes missing while the directory exists in
git.

## Measured

Scratch repo, four tracked files, poisoned exactly as a sparse job leaves it:

| state | files on disk | core.sparseCheckout | skip-worktree bits |
|---|---|---|---|
| poisoned | 1 / 4 | true | 3 |
| clear skip-worktree only | 1 / 4 | **true** | 0 |
| clear sparse config only | 1 / 4 | unset | **3** |
| **clear both** | **4 / 4** | unset | 0 |

So neither half alone is sufficient, which is why `#2545` as first written would not
have fixed the missing-file failures.

Also reproduced the other symptom directly: after a sparse job, a plain
`git checkout --force` exits 0 and `other.txt` is simply absent, with no error line at
all. The `not uptodate; will not remove` variant is the same disease when a stale
`skip-worktree` path is also dirty.

## What changed

`.github/actions/recover-workspace/action.yml` now clears the sparse config alongside
the skip-worktree bits:

```bash
if [ "$(git config --local --bool core.sparseCheckout 2>/dev/null || echo unset)" = "true" ]; then
  echo "::warning::stale core.sparseCheckout=true left by an earlier job; clearing it so this checkout is complete"
  git config --local --unset-all core.sparseCheckout || true
  git config --local --unset-all core.sparseCheckoutCone || true
  rm -f "$(git rev-parse --git-path info/sparse-checkout)" 2>/dev/null || true
fi
```

Composite actions cannot run before `checkout`, so the per-workflow inline step in
`#2541`/`#2543`/`#2544` still matters; it needs the same sparse clause. This PR makes
the shared action correct for every job that invokes it after checkout (the tree is
repaired before the job's own steps run), and the follow-up is to paste the same clause
into the three inline steps.

## Risk

It only unsets local config keys and removes a local index file. It never deletes
tracked content and never touches untracked files, so a prior job's non-git artifacts
survive. On a fresh hosted runner `.git` is absent and the earlier guard exits first.

## Verification

- YAML parses; single composite step unchanged in name and shell.
- The four-state table above is the measured proof, run in a scratch repo seeded with
  four tracked files and a real `core.sparseCheckout`/index poison.
- CRLF preserved, zero bare LF bytes.
