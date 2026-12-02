# Worktree prune — 2026-12-02

## Why this was done

`git worktree list` held **79 registered checkouts**. Only 15 of them live in
`.worktrees/`; the other 64 were left behind by other agents in `/tmp`,
`~/.kilo`, `~/.copilot`, `~/.gemini`, `~/.local/share/kilo` and in
`findtorontoevents_antigravity.ca-worktrees/`. Those are full checkouts of a
800k-file repo, so each stale one costs ~1.4 GB and, worse, every one of them
is a candidate for the VS Code watcher to crawl.

Disk before: **763 GB used / 106 GB free (88%)**.

## How each checkout was judged

Nothing was deleted on a guess. For every registered worktree the scan recorded:

| Signal | Command | Meaning |
|---|---|---|
| exists | directory present? | a missing dir is stale git admin data |
| dirty | `git status --porcelain` (tracked lines) | uncommitted edits would be lost |
| untracked | `git status --porcelain` (`??` lines) | new files would be lost |
| unpushed | `git rev-list --count HEAD --not --remotes` | commits that exist nowhere else |
| locked | `git worktree list --porcelain` (`locked`) | removable media / deliberately held |
| size | `du -sm` | what reclaiming it is worth |

Removal used `git worktree remove` **without `--force`**, so git itself refuses
any checkout that turns out dirty or holds untracked files. The `--force` flag was
deliberately never used.

## What was removed

**31 checkouts, 44.2 GB** (sum of `du -sm`; confirmed by `df`: 763 GB → 719 GB
used, 151 GB free). They were clean, untracked-file-free and had **zero commits
outside every remote**, mostly `/tmp/wt-*` scratch checkouts of `origin/main`.

One removal failed: `/tmp/cov` (13 MB). Re-running `git worktree remove /tmp/cov`
is the retry; a failure there is git refusing the directory, not data loss.

## What was kept, and why

**48 checkouts remain registered** (was 79).

- **6 with unpushed commits** — deleting the directory is safe, deleting the
  branch is not, but they are someone else's work in progress, so they were left
  alone: `cypress-wishbone` (15 commits), `feat/weather-compact-layouts` (13),
  `cis-vr-coding-guide` (5), `copilot-weather-tv-2026-11-01` (2),
  `quant-audit-2026-11-14` (2), `recent-picks-stats` (4).
- **33 dirty** — uncommitted edits. Notably `fc-weather-deploy` (111 changed
  files), `cis-vr-coding-guide` (112), `mental-health-resource-enrichment` (111),
  `/tmp/afix` (3108), `/tmp/ghrun-copilot`, `/tmp/sub2`, `/tmp/sub3` (2250 each).
- **8 untracked-only** — new files that exist nowhere else.
- **All 15 `.worktrees/` checkouts are dirty**, so the 17 GB `.worktrees/` tree
  was *not* touched. That is the biggest remaining win, but it is other agents'
  uncommitted work: it has to be committed or explicitly discarded by its owner
  before the directories can go.
- The main worktree itself.

## Reproduce

```bash
git worktree list | wc -l
git worktree list --porcelain | grep -c '^worktree '
# per-checkout safety data (the exact scan used here)
for p in $(git worktree list --porcelain | awk '/^worktree /{print $2}'); do
  printf '%s\tdirty=%s\tuntracked=%s\tunpushed=%s\n' "$p" \
    "$(git -C "$p" status --porcelain -uno | wc -l)" \
    "$(git -C "$p" status --porcelain | grep -c '^??')" \
    "$(git -C "$p" rev-list --count HEAD --not --remotes)"
done
```

## Following the rules

- No `--force`, no `git clean`, no branch deletion, no worktree of another agent
  with local work removed.
- No destructive command outside this repo: every path removed was a checkout
  *registered in this repo* (`git worktree remove` is the supported way to retire
  one).
- Temp scratch of my own (patch-check worktrees under `/tmp`) removed earlier.

## What is left on disk

| Path | Size | Note |
|---|---|---|
| `.git` | 21 GB | pack files; `git gc` is the lever, not deletion |
| `.worktrees/` | 17 GB | 15 dirty checkouts — needs their owners to commit first |
| `.venv/` | 8.5 GB | excluded from the editor; keep for tooling |
| `.kilo/` | 1.5 GB | excluded from the editor |
| `.git-corrupt-1779736138` | 1.8 GB | single pack file, kept |

`df` after: **719 GB used / 151 GB free (83%)**.
