# 2026-12-09 — Root filesystem at 89%: stale worktree purge + disk_guard extension

## What was broken

`/` (916G) was at 89% used, 102G free, after the 2026-12-08 fill was only partially
recovered. Root causes found:

1. **46 registered git worktrees** of `findtorontoevents_antigravity.ca` at
   1.1–1.8 GiB each (~38 GiB). Most lived in agent session trees
   (`~/.copilot/session-state`, `~/.config/superpowers`, `~/.kilo`, `~/.kb`,
   `~/.gha-wt`, `~/.gemini/.../scratch`) and in `/tmp`. `bin/disk_guard.sh`
   only scanned `/tmp` *and* blanket-protected the session trees, so nothing
   ever pruned them.
2. **28.2 GiB of unused Docker images** (three images, one running).
3. **A duplicate 53 GiB model copy**: `~/.local/share/strata/Strata-data/models/IQ3_S`
   held a byte-identical copy of `~/strata-models/IQ3_S/...-00001-of-00002.gguf`
   plus an *incomplete* 2.8 GiB `.part` of part-2 whose complete version already
   existed in `~/strata-models`.
4. Stale project clones (`findtorontoevents_antigravity_ca`, `fte_copy_trader_fix`,
   `antigravity_review`, `work/findtorontoevents.ca`, ServiceNow clones,
   `FREELLM`, swarm repos).

## What changed

- Removed 32 stale worktrees via `git worktree remove` (26 fully clean, 6 dirty
  but stale whose branches were already merged). Uncommitted diffs of the dirty
  set were exported to `~/worktree_patches_20261209/` **before** removal.
  Branch refs live in the shared `.git`, so no commits were lost. Kept every
  worktree with recent (Dec 7–9) uncommitted work and the one with a live
  process (`~/.kilo/worktrees/reviewghactions-v2`, `browse mcp`).
- `docker image prune -a` → 28.2 GiB reclaimed; `open-webui` container
  verified still `Up (healthy)`.
- Deleted the redundant/partial `Strata-data/models/IQ3_S` copy → 53 GiB.
  The complete copy in `~/strata-models/IQ3_S` was verified present.
- Purged 10 stale clones after `git bundle create --all`, plus dirty-file and
  stash lists, into `~/purged_repo_bundles_20261209/` (257 MiB).
  **Known gap:** the bundle for `findtorontoevents_antigravity_ca` failed
  (partial-clone/promisor objects), so its 4 local-only commits were not
  preserved. Only its 17 dirty file paths were recorded.
- Cleared `~/.cache/act`, `~/.cache/gha-scrape-profile`, npm cache, repo
  `__pycache__`.

### `bin/disk_guard.sh` (same 04:17 cron, no new job)

- Candidate set is now **every registered worktree of the main repo** under
  `$HOME` and `/tmp`, not only `/tmp`.
- Agent session trees (`~/.copilot`, `~/.config/superpowers`, `~/.kilo`,
  `~/.kb`, `~/.gha-wt`, `~/.gemini`) are no longer blanket-protected — that
  protection is what let the backlog grow. They are now governed by the
  existing gates: not in use by any process, no modified tracked files, HEAD
  fully contained in a remote-tracking ref, and inactive for `MAX_AGE_HOURS`.
- The main checkout can never be a candidate; a worktree nested inside it is
  only eligible when the main repo gitignores it (so no tracked file can go).
- New step 3b: `docker image prune -af` (running containers' images untouched).
  Disable with `DISK_GUARD_DOCKER=0`.
- Still protected: `reports/gha_tracker`, `~/gha_tracker_watch`,
  `~/strata-models`, `~/.local/share/strata`, `~/build`, runners,
  `~/.local/share/`.

## Verification

- `bash -n bin/disk_guard.sh` → syntax OK.
- `disk_guard.sh --dry-run --no-fetch` → 20 candidates, 4 correctly eligible,
  16 correctly kept with reasons (`in use by pid`, `uncommitted tracked
  changes`, `N commit(s) not on any remote`, `inside the main repo but not
  gitignored`, `protected path`).
- `df -h /`: 102G free (89%) → **226G free (75%)**.
- `git status` and `git worktree list` in the main repo still work; main
  checkout untouched.

## Left for a human decision

`~/strata-models` (244G, four quantised Qwen3.8/Qwen4 model sets, idle since
Dec 5), `~/build` (27G — **in use**, two `llama-server` processes run from
`build/gguf`), `~/.ollama` (18G), `.git` packs (17.5G; `git gc` threshold in
disk_guard is 25.6G), and journal vacuum (needs sudo).

---

## Round 2 (2026-12-09, 01:30–02:40Z) — target 89% → 72%

Additional reclaim after the first pass, all verified before deletion:

| Action | Reclaimed |
|---|---|
| `git gc --prune=now` on the main repo | 18G → **7.5G** (`size-pack` 17.05 GiB → 5.78 GiB) |
| Removed duplicate `Strata-data/models/IQ3_S` (byte-identical copy + incomplete `.part`) | 53G |
| 10 stale project clones (bundled first) | ~8G |
| `.cache/act`, `.cache/gha-scrape-profile`, npm cache, `__pycache__` | ~1.8G |
| `journalctl --vacuum-size=300M` (1.8G → 277M) + `apt-get clean` | 3.0G |
| 16 disabled snap revisions + `snap set system refresh.retain=2` | 2.8G |
| Superseded `claude/versions/2.1.314`, `cursor-agent` 2026.06.11 + 2026.06.19, litellm restart log, `.pytest_cache` | 0.66G |
| Extracted `ollama-linux-arm64.tar.zst` installer + `_work` of a runner with no live listener | 5.9G |

**gc caveat:** it exited non-zero with `fatal: bad tree object …` at the *prune*
stage (normal for a `blob:none` promisor clone), plus 43 `Could not read`
warnings during repack. Verified afterwards: `git ls-tree -r HEAD` walks 51,851
files, blob probe OK, `git fsck --connectivity-only` reports nothing,
`git fetch` works, 371,406 commits intact. Not damaged.

### Peer review corrections (COMS, copilot-gha-6509) — accepted

- **KEEP `~/.local/share/kilo/snapshot/2f875ec0…`**: `kilo.db` maps that project id
  to `/home/eaguiar2015/findtorontoevents_antigravity.ca` with **1,580 sessions**;
  it holds 1,934,791 git objects / 880 MiB of rollback data. My first-pass
  "893M old snapshot" endorsement was wrong and was withdrawn on the bus.
- **KEEP `chromium-1117` + `ffmpeg-1009`** in `~/.cache/ms-playwright`: the
  installed `playwright/driver/package/browsers.json` requires them (and
  firefox 1449, webkit 2003). They are load-bearing, not free cache.
- `chromium_headless_shell-1208` / `ffmpeg-1011` are not required by that package
  but were left alone (the npx `playwright-mcp` may own them).

### Final state

249G free / 72% used (from 102G / 89%). 16 worktrees registered (from 46).

Remaining 620G: `strata-models` 244G, `/usr/share/ollama` 132G (root-owned model
store), `~/.local` 32G, `~/build` 27G (in use by two `llama-server` processes),
repo 24G, `~/.ollama` 18G (`inkling-2-mini`, unique, not in the system store),
`~/.gemini/antigravity-cli` 11G, venvs 5.7G, runners ~18G, `/swap.img` 16G.

### Round 3 (2026-12-09, 04:15Z) — Ollama duplicate prune

The Windows move took `~/strata-models` from 244G to 78G. The next largest owner
of avoidable bytes was the root-owned Ollama store, which held several
redundant builds of the same weights plus one model that had already failed the
coding bench. Removed with `ollama rm` (which deletes the blobs, not just the
manifest):

| Removed (system store, `OLLAMA_HOST=:11434`) | Size | Reason |
|---|---|---|
| `qwen3:30b-a3b` | 18G | bench: 0/14 coding, long-context JSON fail |
| `qwen3-coder:30b` | 18G | duplicate of `qwen3-coder:30b-top6`, the tag LiteLLM uses |
| `qwen3:4b` | 2.5G | duplicate of `qwen3:4b-instruct-2507-q4_K_M` |
| `qwen3-4b-instruct-2507-qt-q4km` | 2.5G | custom re-import of the same weights |

Checked before deleting: no runtime config names any of the four. The only
non-bench reference was the untracked scratch file `ALT_PARALLELSWARM/agents.yaml`
(`model: qwen3:30b-a3b`), which was repointed at `qwen3.5:35b-a3b` in the same
step.

**Deliberately kept:** `~/.ollama` (18G, `inkling-2-mini`). An earlier note
called it an orphan because it is absent from `ollama list`; it is not — a
second, user-level `ollama serve` (pid 3254, `.local/ollama-0.40.21`) owns that
store and the manifest is intact.

**Effect:** `/usr/share/ollama/.ollama/models` 132G → 93G (23 → 19 models);
`/` 412G free / 53% → **451G free / 49% used** immediately after the prune
(448G once two temporary verification worktrees were checked out).
