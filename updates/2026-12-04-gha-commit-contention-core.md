# GHA commit-path contention core (2026-12-04)

**Lane:** theorylab · **Issue:** [#1389](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389)  
**Related:** #1390 (ETF → `safe_commit_push`), #1394 (CT `MAX_TOTAL_SECONDS=900`)

## Problem

Main sees ~2410 commits/day. Many scheduled writers race on `git push` / rebase and fail with push-rejected or budget exhaust. Per-workflow patches (#1390, #1394) help one caller; a shared helper default beats rewriting dozens of YAMLs.

## Inventory (active `.github/workflows/`)

| Path | Count | Notes |
|---|---:|---|
| `safe_commit_push.sh` | **24** | add+commit+push helper |
| `safe_push.sh` | **~226** | push-only after local commit |
| `stefanzweifel/git-auto-commit-action` | **3** | ETF month-end migrated; sports-betting-refresh, weekly-filter remain |
| Raw / hand-rolled `git push` | **~25** | loops with short sleep; no shared jitter/budget |

`safe_push.sh` already had ref-lock extended jitter + sleep caps. **`safe_commit_push.sh` did not** — pure exponential `3/6/12/24/48` with no jitter, so concurrent finishers stayed synchronized.

## Change (this PR)

Single-file systemic fix in `.github/scripts/safe_commit_push.sh`:

1. **Initial desync jitter** (0–12s, `SAFE_COMMIT_INITIAL_JITTER_MAX`) before attempt 1  
2. **Jittered backoff** on reject/GH013/generic failure (aligned with `safe_push.sh`)  
3. **`MAX_BACKOFF_SLEEP`** cap (default 45s) so sleeps cannot burn the whole budget  
4. **`MAX_RETRIES` 5→8** (override via `SAFE_COMMIT_MAX_RETRIES`)  
5. **`MAX_TOTAL_SECONDS` 300→360** (ETF/CT keep their higher env overrides)  
6. Header documents the recommended `contents: write` + per-workflow `concurrency` template  
7. `RANDOM` seeded from `GITHUB_RUN_ID` so co-scheduled runners diverge

**Not done (deferred):** a global `concurrency: group: git-writers-main` — would serialize ~250 writers and needs product input on acceptable queue latency. Job partitioning for Copy Trader’s 6GB rebase remains a CT-specific follow-up.

## Recommendation

**Ship now.** Low blast radius (one script, env-overridable). Benefits all 24 `safe_commit_push` callers immediately; does not replace migrating raw-push / auto-commit workflows.

## Top 10 still at risk after this PR

1. `copy-trader-intelligence.yml` — structural rebase on large tree (budget alone insufficient)  
2. `audit-dashboard.yml` — hand-rolled push amid heavy publish  
3. `picks-now-refresh.yml` — raw `git push` loop  
4. `crypto-intraday-sim.yml` — frequent raw push  
5. `sleeve-daily.yml` — raw push  
6. `strategy-hub-db-publish.yml` — raw push  
7. `provenance-verify.yml` — intentionally bypasses `safe_push.sh`  
8. `kalshi-snapshot.yml` — bare `git push`  
9. `sports-betting-refresh.yml` — still on `git-auto-commit-action`  
10. `weekly-filter.yml` — still on `git-auto-commit-action`

## Verify

```bash
bash -n .github/scripts/safe_commit_push.sh
# After merge: watch CT / ETF / OBI / money-ready-snapshot commit steps for fewer budget-exhaust fails
```
