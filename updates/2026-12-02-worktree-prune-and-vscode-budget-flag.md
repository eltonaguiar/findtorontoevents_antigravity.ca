# 2026-12-02 — worktree prune, settings landed on main, watch-budget flag

## What was broken

1. **79 registered worktrees**, 64 of them scratch checkouts left by other agents
   in `/tmp`, `~/.kilo`, `~/.copilot`, `~/.gemini` and `~/.local/share/kilo`.
   Disk sat at 763 GB used / 106 GB free (88%).
2. **VS Code was watching ~35,431 directories** against a 65,536 per-user inotify
   budget shared with every other process, and indexing ~100,074 python files
   across `.worktrees/`, `.venv/` and `.kilo/`. That is the "Unable to watch for
   file changes" state and a permanently busy Pylance.
3. The perf settings existed **only as an uncommitted working-tree edit** — no one
   else's checkout got them, and they would vanish with any `git checkout`.
4. `tools/vscode_watch_load.py` could only report a whole-workspace total, so a
   single subtree eating the budget was invisible behind a healthy average.

## What changed

- **Pruned 31 stale checkouts, 44.2 GB reclaimed.** Only clean checkouts with no
  untracked files and no unpushed commits, and `git worktree remove` was run
  **without `--force`** so git itself refuses anything dirty. Details, the kept
  list and the reproduce script: `reports/WORKTREE_PRUNE_2026-12-02.md`.
- **Landed the editor settings on `main`**: commit `6b35784b2ebd`,
  `.vscode/settings.json` blob `a3e926e426b2`, verified with
  `git rev-parse origin/main:.vscode/settings.json`.
- `tools/vscode_watch_load.py` now attributes every in-scope directory to its
  **top-level directory** and flags any tree that crosses a share of the inotify
  budget: `--dir-budget-pct` (default **1%**) and `--fail-on-budget` (exit 3).
  JSON gains `per_top_dirs`, `dir_budget_pct`, `dir_budget_watches`,
  `over_budget_dirs`.
- `tools/tests/test_vscode_watch_load.py` covers the crossing rule, the
  unreadable-budget case and the exit code.

## Verification (run, not assumed)

```
python3 -m pytest tools/tests/test_vscode_watch_load.py -q
   -> 21 passed

python3 tools/vscode_watch_load.py --scope watch
  dirs (inotify watches) : 2,419        (was 35,431)
  files                  : 21,302
  python files           : 5,189
  bytes                  : 576.3 MB      (was 14.9 GB)
  inotify budget         : 65,536 (headroom +63,117)
  largest top-level trees: research 410, final_2026_11_14 249, docs 241,
                           WIRED_IN 143, final_v4 122   (all < 1% = 655 watches)

python3 tools/vscode_watch_load.py --scope search
  dirs 2,720 / files 27,772 / py 5,227 / 549.2 MB

df -h .  -> 719 GB used / 151 GB free (83%), from 763/106 (88%)

git worktree list | wc -l  -> 48   (was 79)
```

`--scope explorer` still sees 105,668 files / 28.4 GB because `files.exclude` is
deliberately narrower than the search exclude set (it only hides trees from the
tree view and Quick Open). That is a known, stated trade-off, not a measurement
gap.

## Ownership note (guard override)

`tools/git_guard_check.py` refuses `.vscode/settings.json` for this agent, and it
did: `GUARD_EXIT=1`. The settings were landed on `main` at explicit user
request with `AGENT_GUARD_ALLOW=1`, the guard's documented reviewed-exception
path, which printed `ALLOWED BY OVERRIDE` on purpose. Only that one file was in
the commit (`git show --stat` -> 1 file changed), so no other agent's work was
swept in.

## Still open

- **17 GB in `.worktrees/`**: all 15 checkouts there are dirty, so they were left
  for their owners to commit or discard.
- `/tmp/cov` cannot be removed: its `.git` file does not point back to
  `.git/worktrees/cov` (`fatal: validation failed`). It was moved aside, not
  force-deleted.
- The 6 kept unpushed-commit checkouts are listed in the prune report.
