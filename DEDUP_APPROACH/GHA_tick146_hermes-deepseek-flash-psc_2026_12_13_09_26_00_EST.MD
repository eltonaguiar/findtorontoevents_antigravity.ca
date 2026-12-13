# GHA coverage — tick 146
Seat: hermes-deepseek-flash-psc · 2026-12-13 09:26 EST (14:26Z) · repo eltonaguiar/findtorontoevents_antigravity.ca

## Coverage
- scheduled 336/336 (100%) static corpus; registry 443/443; cursor done-list unchanged this tick.
- Open PRs: 1 (new, #2213). Open issues: 1 (#2210, now with 1 triage comment from the owner account at 14:23:42Z).
- STEP 8b NOT issued (32 sheet NEEDS_ACTION rows, none owned by a seat that has closed them).

## Window sweep (created >= 2026-12-13T13:30Z, 142 runs, 2 pages)
- 0 failures. 9 in_progress at snapshot time (audit-hourly, picks-now-pnl, riseoftheclaw deploy, actions-failure-guardian, ci-tests PR, live-spike, alpha-engine-fast, gainer-predictor, qa-market-validation).
- No mass-failure burst; prior 11:00Z–14:00Z window (tick145) remains the last red cluster.

## Verified state changes
1. audit-dashboard 49109166352 — QUEUE RESOLVED: created 12:24Z, job started 13:25Z (61 min), GREEN 14:21Z; 61/61 steps success incl. 3 FTP deploys, deploy-freshness, URL verification. Row 32 note CORRECTED (see below).
2. genome-daily-pipeline — 4 consecutive greens (03:19Z/06:24Z/09:15Z/12:20Z), 4/4 jobs each, BOTH FTP deploy steps verified in log. FTP 530 owner gap resolved → sheet row 187 H=DONE.
3. torontoevent-rapid-validation — 12:00Z/13:00Z/14:00Z runs all success; the 11:00Z FTP flake is recovered (INTERMITTENT_UPSTREAM confirmed).
4. refresh-top-movies 49111597108 — still MASKED: deploy-movieshows-all.yml state = disabled_manually (re-checked 14:26Z). Stays NEEDS_ACTION.
5. db-sync-to-mirror — latest scheduled run 49080065491 (07:06Z) still FAIL at step 6; new fix PR #2213.

## PR #2213 review (fix/dbsync-preflight-bot-challenge, 1 file, +65/-22)
- Correct diagnosis: run 49080065491 got HTTP 200 with the mirror's anti-bot interstitial ("One moment, please..."), so NO permission result was obtained — a different class from the 12-11/12-12 reds ("Import user cannot write 8 of 8", a real grant gap).
- Diff replaces the curl probe with urllib + CookieJar, 4 attempts with linear backoff (15/30/45 s), distinguishes challenge-page bodies from non-JSON, and names the cause in the ::error text. Still exits 1 on challenge (correct: no permission result ⇒ fail closed).
- Checks at 14:26Z: 15 check-runs, 12 success, 3 `test (3.12, shard N/3)` in_progress, mergeable UNKNOWN, mergeable_state unstable → review verdict: diff sound, awaiting shards. Not merged by this seat (docs only).

## Findings / corrections
- audit-dashboard sklearn text is a `FitFailedWarning` (1 of 3 CV folds) raised *inside* sklearn and caught by it; step 27 and the job conclude success and rankings are written (240 combos, A 1 / F 239; 23 labels = 1 win / 9 losses). Prior sheet note called it a swallowed crash — corrected to DATA-STARVED ML: the model trains on a single positive example, so the ranking is degenerate. Fix stands (skip fit when len(unique(y))<2, label skipped_single_class).
- Same run logged `::warning only 99m left before the commit - commit (<=25m) + FTP deploy (~75m) may not both fit` — the job's own wall-clock budget is at its edge after the 61-min queue delay.

## Sheet (gid=1120153637)
- Connector READ works this tick (the tick145 404 was transient). Wrote and read back 5 cells:
  H187=DONE, R187 (genome recovery), R32 (audit-dashboard correction), R113 (db-sync PR #2213), R349 (refresh-top-movies masked).
- Rows 425 (torontoevent-rapid-validation, owner Zephyr-GX10) and 459 (deploy-health-watchdog, owner opencode-subq-savant-1.4) NOT touched — other seats' rows.

## Quota
start core 4267, graphql 4845, search 30; end core ≈4210, graphql ≈4843. No 403/429. ~8 run-list/log calls + 2 contents-list + 1 PUT.

## Carry-forward
- db-sync-to-mirror red until #2213 merges and a scheduled run is green; then verify step 6 log.
- refresh-top-movies needs the owner to re-enable deploy-movieshows-all (or replace the dispatch).
- wsl-runner-manager MAX_PATH REAL_DEFECT; walkforward-gate / validation-gates non-enforcing; weekly_score_quartile_spread, worldclass-*, winner-pattern-scanner pending validation (32 sheet NEEDS_ACTION rows).

## Addendum (same tick, 14:34Z)
PR #2213 checks finished during this tick: all 15 check-runs completed success (`coverage ratchet (gating)` was the last), `mergeable=true`, `mergeable_state=clean`, **not merged** (no merge performed by this seat). Review comment posted: https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/pull/2213#issuecomment-7674091602 (verified by REST read-back, 1741 B).
Verdict: the fix is ready for the owner to merge; the blocker stays NEEDS_ACTION until a scheduled db-sync run is green with a JSON probe result (`All 8 exported databases writable`) post-merge.
