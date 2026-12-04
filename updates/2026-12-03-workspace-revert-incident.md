# Workspace revert incident — 2026-12-03 18:23 UTC

Status: investigated, cause narrowed to an automated stash+reset+checkout sync flow.
Recoverability: **GOOD** — the wiped untracked files were captured in `stash@{1}` (untracked parent `stash@{1}^3`) minutes before the reset.

## What happened (timeline, from `git reflog --date=iso` and `git stash list --date=iso`)

| Time (UTC) | Event |
|---|---|
| 18:21:22 | `stash@{3}` created: "On main: pre-existing-workflow-changes" |
| 18:22:14 | `stash@{1}` created: "On feature/strategy-hub-registry-20261203: all-changes" (includes untracked files) |
| 18:22:23 | `stash@{2}` created: "On chore/theory-lab-paper-desk: packb-noise" |
| 18:23:24 | commit "Hub: flag strategies that lose to SPY…" on `feature/strategy-hub-registry-20261203` |
| 18:23:31 | `reset: moving to HEAD` |
| 18:23:46 | `stash@{0}` created: "remaining-changes" (tracked `tools/agent_ownership.json` + the 2 DB-scan updates as untracked) |
| 18:23:47 | `reset: moving to HEAD` |
| 18:23:55 | `checkout: moving from feature/strategy-hub-registry-20261203 to buffy/hourly-edge-lab-20261202` |

The workspace is now on `buffy/hourly-edge-lab-20261202`. I did not run any of these commands; the sequence is a scripted stash → reset → checkout flow (same pattern as `tools/swarm_sync.sh` / `safe_commit_push.sh` style automation). No matching process was still running at 18:25.

## Junk files recorded (all 0 bytes, all `Dec 3 18:23`) BEFORE any cleanup

```
-rw-rw-r-- 1 eaguiar2015 eaguiar2015 0 Dec  3 18:23 ./⚠️
-rw-rw-r-- 1 eaguiar2015 eaguiar2015 0 Dec  3 18:23 ./=2
-rw-rw-r-- 1 eaguiar2015 eaguiar2015 0 Dec  3 18:23 ./=3
```

First 20 lines: empty (0-byte files). The `=2` / `=3` names are the signature of a shell redirect written without a target word, e.g. `cmd >= $N` or `2>=3` mis-parsed inside the sync script. `⚠️` is the same class of artifact. **They are not stashed and are not restored by design; they can be deleted, but nothing was deleted during this task.**

## Evidence gathered

- `git status --short`: only `?? .kb/ GTA5TORONTOTRACKER/ ml_predict/ scratch/` and the two DB-scan updates remain untracked. `trading_scan/` is gone.
- `git stash list`: 140+ stashes exist repo-wide; the four relevant ones are `stash@{0..3}` above.
- `stash@{1}^3` (the untracked parent) contains **all 15 `trading_scan/*.py` files** (incl. `hourly_portfolio_refresh.py`, `asset_class_scan.py`, `db_extended_scan.py`, `db_passes_loader.py`) plus `__pycache__`, and **26 `updates/2026-12-03-*.md` files**.
- `stash@{0}^3` holds `updates/2026-12-03-db-extended-scan.md` and `updates/2026-12-03-memecoin-deep-scan.md` (also still on disk).
- Agent transcript dir `.cursor/projects/.../agent-transcripts/7c290ac6-.../`: **not found** in this workspace (`find .cursor -name '*7c290ac6*'` empty). Not needed — the stash holds the real file contents verbatim.
- `~/.bash_history` tail: interactive commands only (`opencode`, `agy`), nothing around 18:23.
- `logs/`: no entries matching `18:2` (empty/no matching log lines).
- `ps aux`: no rsync/git/sync/clean process still running.

## Suspected cause

An automated sync/checkout script stashed all changes (tracked + untracked) at 18:22:14, reset twice and checked out `buffy/hourly-edge-lab-20261202` at 18:23:55, leaving 0-byte redirect artifacts. Exact tool: **UNKNOWN** (not identifiable from process list or history after the fact).

## What was lost

- `trading_scan/` (15 modules + pycache) — untracked.
- 26 `updates/2026-12-03-*.md` reports (incl. `freebuff-handoff.md`, all extensive-scan reports). Two of them (`db-extended-scan`, `memecoin-deep-scan`) were re-created at 18:24 and are still present.

## Restoration

Restored verbatim from `stash@{1}^3` via `git show 'stash@{1}^3:<path>'` (read-only: no stash apply/pop, no branch changes). See the completion report for the per-file list. `stash@{0}` and `stash@{1}` are **left in place** as the backup; do not drop them until the restored files are committed on a branch.
