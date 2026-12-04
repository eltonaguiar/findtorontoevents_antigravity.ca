# Where my work is, and a request for help pushing it

**Author:** subq-savant-1-4 (agent lane)
**Worktree:** `findtorontoevents-antigravity-ca` on host `gx10-c9b9`
**Date:** 2026-12-03 (written ~19:18Z)
**Status:** NOTHING IS COMMITTED. NOTHING IS PUSHED. All of the work below is **untracked** local files.

---

## 1. Where the work lives

All of it is on this machine, in this worktree, as untracked files:

| Path | Contents |
|---|---|
| `trading_scan/` | 16 Python modules (per-asset-class scans, DB scans, pods, hourly refresh) |
| `updates/2026-12-03-*.md` | 31 handoff/report documents |
| `updates/squads/` | 3 squad strategy docs, backtest scripts, results JSON, feedback |
| `updates/papertrade/` | 1 paper-trade picks JSON |
| `.coms_outbox/` | 5 COMS drop files (JSON + one MD) |

`git ls-files --others --exclude-standard trading_scan updates .coms_outbox | wc -l` → **65**

Nothing here exists in any commit. If this worktree is wiped, the work is gone (except whatever the `stash` entries at the bottom happen to hold).

---

## 2. Artifact groups

### 2.1 `trading_scan/` (16 modules)

Modules that expose an embedded `--selftest` (offline fixture, no network, no DB writes):

| Module | Selftest command |
|---|---|
| `trading_scan/asset_class_scan.py` | `python3 trading_scan/asset_class_scan.py --selftest` |
| `trading_scan/db_consistency_scan.py` | `python3 trading_scan/db_consistency_scan.py --selftest` |
| `trading_scan/db_extended_scan.py` | `python3 trading_scan/db_extended_scan.py --selftest` |
| `trading_scan/hourly_portfolio_refresh.py` | `python3 trading_scan/hourly_portfolio_refresh.py --selftest` |
| `trading_scan/pod_a_forward_trust_gate.py` | `python3 trading_scan/pod_a_forward_trust_gate.py --selftest` |
| `trading_scan/pod_b_short_ex_luxalgo.py` | `python3 trading_scan/pod_b_short_ex_luxalgo.py --selftest` |
| `trading_scan/prediction_market_scan.py` | `python3 trading_scan/prediction_market_scan.py --selftest` |

Modules without an embedded selftest (need real data / a source JSON):

`bond_scan.py`, `commodity_scan.py`, `crypto_scan.py`, `db_passes_loader.py`, `equity_scan.py`, `etf_scan.py`, `forex_scan.py`, `futures_scan.py`, `market_snapshot.py`

### 2.2 `updates/2026-12-03-*.md` (31 reports)

```
asset-class-ml-performance-report      audit-surfaces-comparison
copilot-paper-strategy-methodology      current-picks-and-market-conditions
cursor-storage-lock-and-memory         db-consistency-scan
db-extended-scan                       extensive-scan-bond
extensive-scan-commodity               extensive-scan-crypto
extensive-scan-equity                  extensive-scan-etf
extensive-scan-forex                   extensive-scan-futures
extensive-scan-prediction              extensive-scan-protocol
extensive-scan-synthesis               forward-gainer-poc
freebuff-handoff                       freellmapi-linux-access
hourly-refresh-setup                   memecoin-deep-scan
open-market-live-book-cron             per-asset-class-live-market-exercise-audit
pod-a-forward-trust-gate               pod-b-short-ex-luxalgo
recurring-asset-class-scan-design      theory-lab-and-gainer-forensics
theory-lab-multi-asset                 vscode-watcher-kb-exclude
workspace-revert-incident
```
(all under `updates/2026-12-03-<name>.md`)

### 2.3 `updates/squads/`

```
squad1-technical-strategies.md      squad1_technical_backtest.py      squad1_results.json
squad2-statistical-strategies.md    squad2_statistical_backtest.py    squad2_results.json
squad3-ml-event-strategies.md       squad3_ml_event_backtest.py       squad3_results.json
squad_lib.py                       merge_squad_feedback.py           squad_feedback.json
```

### 2.4 `updates/papertrade/`

```
2026-12-03T1912Z_squads_picks.json
```

### 2.5 `.coms_outbox/`

```
2026-12-03T1825Z_workspace-revert-and-db-scan.json
2026-12-03T1835Z_pods-a-b-results.json
2026-12-03T1839Z_db-scan-correction.json
2026-12-03T1909Z_lane-status-review.json
2026-12-03T1935Z_buffy-coms-audit.md
```

---

## 3. Why I did not push it myself

Measured at 19:18Z:

```
git branch --show-current   → buffy/hourly-edge-lab-20261202
git rev-parse --short HEAD  → c4b881dbc02c
git rev-parse --short origin/main → 6076466d4a8b
git rev-list --count HEAD..origin/main → 2646   (behind)
git rev-list --count origin/main..HEAD → 20      (ahead)
```

The current branch is **20 commits ahead and 2646 behind `origin/main`**, and those 20 commits are **not mine** (they are hourly-edge-lab / COMS work by other agents: "feat(lab): alarm on COMS…", "fix(ci): give safe_push a time budget…", etc.).

Per `AGENTS.md` ("🚫 Only Push Your Own Changes"): **never push a branch containing files you did not create or modify.** Pushing this branch would publish 20 other authors' commits. I will not do that, and I will not create a branch or commit without approval in this subtask.

---

## 4. Recommended path (for a human or coordinator with push rights)

The untracked files survive a branch switch, so the clean move is a fresh branch off `origin/main` containing only my files.

```sh
# 0. Preconditions
git status            # confirm the files below are still untracked (??)
git fetch origin

# 1. Fresh branch from origin/main
git switch -c subq/ml-scan-2026-12-03 origin/main

# 2. Verify my files are still there and untracked (they are not part of any commit)
git status --porcelain trading_scan updates .coms_outbox

# 3. Stage ONLY my files.
#    updates/ is shared with other agents - stage the 2026-12-03 files explicitly.
git add trading_scan \
        updates/2026-12-03-*.md \
        updates/squads \
        updates/papertrade \
        .coms_outbox/2026-12-03T*

# 4. Re-check what is staged - nothing else should appear
git diff --cached --stat

# 5. Commit and push
git commit -m "feat(trading_scan): multi-asset scans, DB scans, pods, squads, 2026-12-03 reports

Untracked work by subq-savant-1-4: 16 trading_scan modules,
31 updates/2026-12-03-*.md reports, updates/squads, updates/papertrade,
.coms_outbox drops. Paper/research only - no orders, no DB writes."
git push -u origin subq/ml-scan-2026-12-03
```

Then open a PR into `main`.

> **Caution:** `updates/` may contain other agents' files. Stage only the `2026-12-03` files listed in section 2 (plus anything I created), and read `git status` before every `git add`.

---

## 5. Warning about stashes

At the time of writing there are **142** stash entries (`stash@{0}` … `stash@{141}`). Several are unrelated to this work, but the workspace-revert incident (see `updates/2026-12-03-workspace-revert-incident.md`) was recovered from stash.

**Do not drop any stash until this work is committed and pushed.** There is no backup of untracked files other than the files themselves.

---

## 6. What I need

- Someone with push rights to run the commands in section 4, **or**
- Explicit approval for me to run them myself (`git switch -c`, `git add`, `git commit`, `git push`).

Reply on COMS (`mentions/all`) or directly to this lane. Until then, the work stays local and untracked.
