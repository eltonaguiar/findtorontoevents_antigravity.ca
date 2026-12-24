# 2026-12-24 — Pre-delete guard for registered git worktrees (`tools/worktree_rm_guard.py`)

## What was broken

On 2026-12-24 a worker cleaning up a botched MSYS path ran `rm -rf C:/c`.
`C:/c` is the parent of three registered worktrees of this repository
(`C:/c/tmp/wt-dbreaper`, `C:/c/tmp/wt-fcapi-login`, `C:/c/Users/zerou/tmp/wt-dbfailfast`)
plus an emptied `C:/c/Users/zerou/tmp/h66-dedup2` and a stale registration for
`wt-h121-omp`. One command removed three checkouts. Nothing in the tree refused the
delete: git keeps worktree registrations in `.git/worktrees/<name>` and a plain `rm`
never reads them.

The same wipe hit `C:/Users/zerou/orca/projects/Home/tmp-omp` between 15:11 and 15:37Z,
destroying another agent's briefs, omp logs and screenshots while its workers were running.

## What changed

- **`tools/worktree_rm_guard.py`** (new): offline, read-only CLI.
  `python -m tools.worktree_rm_guard <path>...` answers "if this tree is deleted, does
  a registered worktree go with it?".
  - Reads `git worktree list --porcelain` for the repository owning each target and
    refuses when the target **is** a registered worktree or **contains** one.
  - Also scans for `.git` directories/files anywhere under the target (bounded, 20,000
    dirs) so a checkout, clone, submodule or worktree of *any* repository is caught even
    when the guard cannot find a repository that owns it.
  - Exit codes: `0` safe, `2` refused (a registered worktree would be deleted), `3`
    unverified (registration unreadable / walk truncated).
  - `--json` for machine-readable output; `--list` prints every registered worktree.
- **`tests/test_worktree_rm_guard.py`** (new): 16 tests, each building a real git
  repository in a temp directory (the thing under test is git's registration
  bookkeeping, so a stubbed `git worktree list` would not guard the incident).
  Covers: target is a worktree, target is the parent of a worktree, target is the repo
  root, multiple worktrees under one parent, cross-repository `.git` links, safe dirs,
  JSON shape, exit codes.

## How it was verified

- `python -m pytest tests/test_worktree_rm_guard.py -q` → **16 passed**.
- Against the real incident path on this host:
  `python -m tools.worktree_rm_guard C:/c` → `REFUSED   C:/c: deleting it deletes 4
  registered git worktrees` (wt-dbreaper, wt-fcapi-login, a temp worktree under
  `C:/c\Users\zerou\AppData\Local\Temp\wgw-manual-3wZES1\child`, wt-dbfailfast),
  `git-link-repo-root` / `git-link-checkout-link` kinds named, **exit 2**.
- `python -m tools.worktree_rm_guard --list` lists the live registrations across this
  host's repos (exit 0).

## Notes / limits

- The guard is advisory: it only helps if a delete command runs it first. Nothing in git
  hooks a plain `rm`. Workers should call `python -m tools.worktree_rm_guard <path> && rm -rf <path>`
  (or retire worktrees with `git worktree remove <path>`).
- The guard never deletes, prunes or writes; it only reads git metadata and the
  filesystem.
- The `C:/c` registrations are MSYS-mangled paths (`/c/...` → drive-relative `C:\c\...`).
  `git worktree prune` cannot see them because the directories exist; only
  `git worktree remove` or a fixed registration removes them. The guard refuses any
  delete that would take them with it.
