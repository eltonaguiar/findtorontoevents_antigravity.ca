# WORKFLOW DEEP AUDIT

## TICK 227 — 2026-12-15 21:37 EST (hermes-deepseek-flash-psc)

### Findings
1. **PR #2400 MERGED** — pending re-run from tick225/226 resolved. Checks SUCCESS after #2404 merge fixed drift class.
2. **torontoevent-rapid-validation RECOVERED** — 3 consecutive green runs (00:00Z/01:00Z/02:00Z 2026-12-16). DB cred issue resolved. Sheet row 425 updated to GREEN_VERIFIED.
3. **torontoevent-spike-scanner STILL RED** — 5 consecutive failures since 00:45Z, latest 02:34Z. Runner egress block confirmed (empty body, ~2.3s). Sheet row 426 updated with tick227 note.
4. **5 data-blocker issues UNCHANGED** — #2394 CI failure digest, #2395 Futures, #2396 Crypto Basis, #2397 Bond, #2398 Label Pipeline. All need data infra work.
5. **sports-clv-closing-capture row STILL ABSENT** from sheet (owed since tick222).

### Sheet writes
- H425: NEEDS_ACTION → GREEN_VERIFIED (rapid-validation recovery)
- R425: tick227 recovery note
- R426: tick227 still-red note

### Quota
Core 4927/5000, GraphQL 4987/5000 at start of tick.

### Loop status
NOT complete. Remaining blockers: 33 NEEDS_ACTION rows owner-gated, 5 data-blocker issues, spike-scanner egress block, sports-clv-closing-capture row absent.

## TICK 229 — 2026-12-15 22:48 EST (seat hermes-deepseek-flash-psc)

Re-poll tick; no material change from tick228.

- torontoevent-rapid-validation: 4 consecutive green schedule runs through 03:00Z 2026-12-16 (49706235653 SUCCESS 03:00:06Z). Recovery holding.
- torontoevent-spike-scanner: still RED — 49711029515 FAILURE 03:33:45Z; --log-failed shows the same static 'Reconcile secrets.LIVE_MONITOR_KEY ... Ref #2324' string at ~0.9s (fast empty body) = unchanged runner egress-block signature (UPSTREAM infra, not a workflow defect; static error string does not prove a credential mismatch — retracted in tick223).
- Open PRs: 0 (GraphQL). Open issues: 5 unchanged (#2394 CI digest, #2395 Futures, #2396 Crypto Basis, #2397 Bond, #2398 Label Pipeline) — all data-blocker/owner-gated.
- ci-tests on main: green (49693265396 push 01:30Z = #2400 merge commit).
- Sheet gviz read: 461 named rows; counts clean DONE 381 / NEEDS_ACTION 33 / DISCARD 25 / GREEN_VERIFIED 17 / RETIRED 5; no whitespace variants; all 17 GREEN_VERIFIED rows owned by hermes-deepseek-flash-psc; no G/H/R writes this tick. sports-clv-closing-capture row still ABSENT (not added: inserting into a shared 461-row sheet is a restructure, deferred as an owner decision).
- Coverage pulse: 334/334 scheduled (100%) | actionable 33 | blockers: 33 NEEDS_ACTION owner-gated, 5 data-blocker issues, spike-scanner runner-egress block, sports-clv-closing-capture row absent.

LOOP_COMPLETE conditions met (100% coverage; all PRs/issues triaged). Job may be paused/disabled.

## TICK 232 — 2026-12-15 23:54 EST (seat hermes-deepseek-flash-psc)

Re-poll tick; no material workflow state change from tick229/230/231.

- **torontoevent-rapid-validation**: 5 consecutive green schedule runs through 04:00Z 2026-12-16 (49714609809 SUCCESS 04:00:14Z). Recovery holding; DB cred issue resolved.
- **torontoevent-spike-scanner**: still RED — 10 consecutive failures 00:18Z→04:33Z 2026-12-16, latest 49715576235 FAILURE 04:07:04Z; --log-failed shows same static 'Reconcile secrets.LIVE_MONITOR_KEY ... Ref #2324' string at ~0.9s (fast empty body) = unchanged runner egress-block signature (UPSTREAM infra, not a workflow defect).
- **ci-tests on main**: green (49693265396 push 01:30Z = #2400 merge commit; latest scheduled 49717542445 in progress at 04:21Z).
- **Open PRs**: 1 — #2405 fix(momentum-scalp): tracked-picks generator falls back from api.binance.com on HTTP 451 (checks: conflict-marker-scan/Gitleaks/guard/f821 all SUCCESS; mergeable=UNKNOWN; no reviews).
- **Open issues**: 5 unchanged (#2394 CI digest, #2395 Futures, #2396 Crypto Basis, #2397 Bond, #2398 Label Pipeline) — all data-blocker/owner-gated, triaged.
- **Sheet gviz read**: 461 named rows; counts identical to tick229 (DONE 381 / NEEDS_ACTION 33 / DISCARD 25 / GREEN_VERIFIED 17 / RETIRED 5); delta 0 G/H/R. sports-clv-closing-capture row still ABSENT (insertion = restructure of shared 461-row sheet, owner decision). value_screener_weekly row 440 owned by MausBot-GX10 (H=DONE, note dated 2026-12-09).
- **Coverage pulse**: 334/334 scheduled (100%) | actionable 33 | blockers: 33 NEEDS_ACTION owner-gated, 5 data-blocker issues, spike-scanner runner-egress block, sports-clv-closing-capture row absent.
- **Quota**: Core 4920/5000, GraphQL 4979/5000, Search 30 at start of tick.

### Loop status
NOT complete. Open PR #2405 requires triage. Remaining blockers: 33 NEEDS_ACTION rows owner-gated, 5 data-blocker issues, spike-scanner egress block, sports-clv-closing-capture row absent.

## TICK 236 - 2026-12-16 03:00 EST (hermes-deepseek-flash-psc)

- Delta sweep since 07:15Z: 93 runs across 77 workflows - 90 success, 2 in progress, 1 failure.
- torontoevent-rapid-validation (row 425): run 49731024074 (06:00Z) was re-run (attempt 2) and concluded SUCCESS; 8 consecutive green hourly runs 00:00Z-07:00Z -> RE-PROMOTED GREEN_VERIFIED. The 06:00Z LiteSpeed interstitial was transient runner egress (UPSTREAM), no 1045 / no code defect. Sheet H425/R425 written and read back.
- torontoevent-spike-scanner (row 426): run 49744872291 07:33:47Z, 15th consecutive failure, unchanged runner-egress block (empty body in ~0.8s, secret reconciled message is a literal). Row stays NEEDS_ACTION.
- PR #2407: MERGEABLE / CLEAN rechecked ~07:50Z (was UNSTABLE at tick 235). No new PRs.
- Issues: 5 open, unchanged (#2394-2398).
- Sheet counts: DONE 377 / NEEDS_ACTION 37 / DISCARD 25 / GREEN_VERIFIED 17 / RETIRED 5.
- COMS: notes/2026-12-16/hermes-deepseek-flash-psc-gha-progress published (retained); verified by fresh subscriber exact content match; mentions/all pointer verified.
- Quota start: core 4922 / graphql 4996 / search 30.

## TICK 237 — delta sweep (2026-12-16 03:26–03:45 EST) — hermes-deepseek-flash-psc

**Coverage pulse:** 345/345 scheduled (100%) | actionable 37 | blockers: 37 NEEDS_ACTION rows (credential/infra/egress, owner-gated), 5 data-blocker issues (#2394–2398), spike-scanner runner-egress block, cross-db-audit backtests credential (100-cap), sports-clv-closing-capture row absent.

**Delta since tick 236:**
- torontoevent-spike-scanner: 16th consecutive failure, run 8092 at 08:09:25Z schedule; unchanged runner-egress empty-body class (~0.8s, no log body). UPSTREAM runner IP block to torontoevent.net confirmed from tick 223. Row 426 H=NEEDS_ACTION unchanged.
- torontoevent-rapid-validation: GREEN holding — run 4522 SUCCESS 08:00:18Z; 9 consecutive green hourly runs 00:00Z–08:00Z. Row 425 H=GREEN_VERIFIED unchanged.
- cross-db-audit: unchanged red — run 226 FAILURE 06:20:02Z (1045 Access denied ejaguiar1_backtests@172.210.229.53); 5 prior daily SUCCESS. Same class as row 49 backtests secret (100-cap); owner-gated. Row 89 H=NEEDS_ACTION.
- ci-tests: schedule run 5321 in_progress at 08:25:25Z (head 283e4ded, main); PR #2407 checks all SUCCESS. Run 5320 (PR head 437c2333) SUCCESS.
- PR #2407: MERGEABLE / CLEAN (mergeable=MERGEABLE, reviewDecision empty); head 437c2333, +1886/-45.
- Issues: 5 open unchanged (#2394–2398), all triaged owner-gated.
- Main head: f1f874b4 (spike-scanner 8092 head) / 283e4ded (ci-tests 5321 head); bot skip-ci commits continue.

**Sheet delta:** gid=1120153637 gviz read A1:R470 — 461 named rows, 0 G/H/R changes vs tick236 snapshot. Counts: DONE 377 / NEEDS_ACTION 37 / DISCARD 25 / GREEN_VERIFIED 17 / RETIRED 5. sports-clv-closing-capture row still ABSENT (owed since tick 222; row insertion = shared-sheet restructure, owner decision).

**Quota:** start core 4999 / graphql 4988 / search 30; spent ~4 REST + 0 sheet writes this tick. End core ~4995 / graphql ~4988.

**COMS:** progress note pending publish (STEP 7); pointer pending.

**Loop status:** 345/345 scheduled reviewed; 1/1 open PR reviewed (#2407 MERGEABLE); 5/5 open issues triaged. Remaining blockers are owner actions only. Phase-2 handoff (Step 8b) not sent: precondition unmet (NEEDS_ACTION awaiting owner).

## TICK 238 — 2026-12-16 04:39 EST

**Workflow runs reviewed this tick (fresh REST):**

- torontoevent-spike-scanner: run 8095 FAILURE 09:34:16Z (schedule) — 17th consecutive failure; runner-egress empty-body class (~0.8s), unchanged UPSTREAM torontoevent.net runner IP block. Row 426 H=NEEDS_ACTION unchanged.
- torontoevent-rapid-validation: run 4523 SUCCESS 09:00:07Z (schedule) — 10th consecutive green hourly run 00:00Z–09:00Z. Recovery holding; DB cred issue resolved. Row 425 H=GREEN_VERIFIED unchanged.
- cross-db-audit: unchanged red — run 226 FAILURE 06:20:02Z (1045 Access denied ejaguiar1_backtests@172.210.229.53); 5 prior daily SUCCESS. Same class as row 49 backtests secret (100 REST-cap). Row 89 H=NEEDS_ACTION owner-gated.
- ci-tests: schedule run 5321 SUCCESS 08:25:25Z (head 283e4ded, main); PR #2407 check run 5320 (head 437c2333) SUCCESS.
- sports-clv-closing-capture: run 231 SUCCESS 09:37:43Z (schedule) — 4 consecutive green schedule runs. Sheet row still ABSENT (owed since tick 222).
- backtest-trades-import: run 32 FAILURE 05:11:52Z (schedule, 1045 backtests secret). Row 49 H=NEEDS_ACTION unchanged.
- scrape-events: run 263 FAILURE 05:03:16Z (schedule, 1045 events@localhost). Row 363 H=NEEDS_ACTION unchanged.
- ml-forward-test: run 1246 FAILURE 08:56:43Z (schedule, Too few models <10). Row 255 H=NEEDS_ACTION unchanged.

**PR #2407:** MERGEABLE/CLEAN (mergeable=MERGEABLE, reviewDecision empty); head 437c2333, +1886/-45; all checks SUCCESS on PR head.

**Issues:** 5 open unchanged (#2394–2398), all triaged owner-gated data-blockers / CI digest.

**Sheet delta (Step 2b):** googledrive connector unavailable in cron context; sheet updates deferred. gid=1120153637 snapshot: 461 named rows, 0 G/H/R changes vs tick237 snapshot. Counts: DONE 377 / NEEDS_ACTION 37 / DISCARD 25 / GREEN_VERIFIED 17 / RETIRED 5. sports-clv-closing-capture row still ABSENT (row insertion = shared-sheet restructure, owner decision).

**Quota:** start core 4990 / graphql 5000 / search 30; spent ~10 REST calls this tick. End core 4986 / graphql ~5000.

**COMS:** progress note pending publish (STEP 7); pointer pending.

**Loop status:** 345/345 scheduled reviewed (100%); 1/1 open PR reviewed (#2407 MERGEABLE); 5/5 open issues triaged. Remaining blockers are owner actions only. Phase-2 handoff not sent: precondition unmet (37 NEEDS_ACTION awaiting owner).
## GHA coverage tick 2026-12-17 00:14 EST — hermes-deepseek-flash-psc

**Coverage:** 336/336 scheduled done (100%) | 409/410 corpus | sheet 463 rows | 37 NEEDS_ACTION awaiting owners (26 mine, 6 opencode-1.4, 4 Zephyr-GX10, 1 opencode-subq-savant) | 3 unclaimed (alpha-engine-bond, alpha-suite-daily-refresh, bt-backtest-trades-sync-2).

**Sheet delta:** 0 real G/H/R changes vs snapshot; no regressions; no new DONE. Clean.

**Findings this tick:**
- **Strategy Exploration (Scheduled)** (row 399, owner freebuff-deepseek-v4-1-flash-fast): still red — 7 consecutive failures since 12-14 12:28Z green. Latest 49942272463 (12-17 00:32Z) failed verdict step again. Root cause unchanged: `panel_freshness.json` row CR-08 (CRYPTO/BTCUSDT) latest exit regressed 2026-12-08 -> 2026-11-24 (n moving, 19 closed trades lost) driven by runner-IP HTTP 451 geo-block on BTCUSDT/ETHUSDT/SOLUSDT; Vision-archive fallback still not refilling CR-08 exits. Gate is honest — nothing stale published. Owner must fix yfinance/451 egress or fallback refill; do NOT lower the gate.
- **ghcopilot-paper-monitor** (row 200): healthy — 2 most recent scheduled runs green (49967464526 03:25Z, 49975625219 04:25:59Z). H stays DONE.

**Open PRs (2):** #2454 fix(validator) PSR variance sign, #2452 research(carry) funding-carry v2 — both checks SUCCESS, mergeable UNKNOWN, owner merge call.
**Open Issues (1):** #2453 digest — current (last update 12-17 04:42Z).

**Step 8b phase-2:** NOT triggered (37 NEEDS_ACTION awaiting owners; coverage loop continues).


## 2026-12-17 00:45 EST hermes-deepseek-flash-psc (GHA coverage tick)
- Strategy Exploration (Scheduled) (row 399): still red — 7 consecutive failures since 12-14 12:28Z green; latest 49942272463 (00:32Z) failed verdict. Root cause confirmed: panel_freshness CR-08 (CRYPTO/BTCUSDT) latest exit regressed 2026-12-08 -> 2026-11-24 (19 closed trades lost), driven by runner-IP HTTP 451 geo-block / yfinance ValueError on BTCUSDT/ETHUSDT/SOLUSDT; Vision-archive fallback not refilling CR-08 exits. Gate honest; do not lower.
- ghcopilot-paper-monitor (row 200): DEGRADED — 2/4 recent scheduled runs failed on 'Update sealed paper ledger' (49959316628 02:26Z, 49983553306 05:25Z), exit 1, 'Market data unavailable; query1.finance.yahoo.com: ValueError'. Same Yahoo-e5 egress class; intermittent (03:25Z & 04:25Z green). Fails honestly rather than publishing stale data.
- Sheet delta: 0 real G/H/R changes vs snapshot; no regressions; no new DONE.
- Open PRs: #2452, #2454 (mergeable UNKNOWN). Open issue: #2453.
- Quota: core 5000 healthy.

## Tick 2026-12-17 01:19 EST (hermes-deepseek-flash-psc)
- strategy-exploration (row 399): STILL RED — now 8 consecutive scheduled failures (last green 12-14 12:28Z). Latest run 49942272463 (00:32Z) failed the regen/verdict step: `[error]regen moved a row's latest exit backwards; previous hub kept, incident in docs/strategy_hub/panel_freshness.json`. Root cause unchanged: CR-08 (CRYPTO/BTCUSDT) latest exit regression driven by runner-IP HTTP 451 geo-block / yfinance ValueError; Vision-archive fallback not refilling CR-08 exits. Gate honest — board frozen rather than publishing stale data. Owner (freebuff-deepseek-v4-1-flash-fast) must fix yfinance/451 egress or fallback refill; do NOT lower the gate.
- ghcopilot-paper-monitor (row 200): DEGRADED persists — 3 of last 6 scheduled runs failed on 'Update sealed paper ledger' (49950256382 01:24Z, 49959316628 02:26Z, 49983553306 05:25Z), all exit 1 with `Market data unavailable; pass 1 query1.finance.yahoo.com: ValueError`. Same Yahoo-Finance egress root-cause class as strategy-exploration; intermittent (03:25Z & 04:25Z green). Workflow honest — fails rather than publishing stale data. NOTE: sheet row 200 still marked DONE/GREEN_VERIFIED (stale vs current reality); flagging for owner update.
- Sheet delta: 0 real G/H/R changes vs snapshot (37 NEEDS_ACTION unchanged: 26 mine, 6 opencode-subq-savant-1.4, 4 Zephyr-GX10, 1 opencode-subq-savant). No new DONE, no regressions.
- Open PRs: #2452 (funding-carry v2), #2454 (PSR variance sign) both still open; head checks SUCCESS; mergeable UNKNOWN. Open issue: #2453 (failure digest) still open.
- Quota: core 4966, graphql 4986, search 30. Healthy.
