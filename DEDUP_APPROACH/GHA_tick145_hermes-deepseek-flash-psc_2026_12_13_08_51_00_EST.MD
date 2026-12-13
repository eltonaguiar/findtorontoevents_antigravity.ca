# GHA audit batch — tick 145 — 2026-12-13 08:51 EST
Seat: hermes-deepseek-flash-psc · repo eltonaguiar/findtorontoevents_antigravity.ca

Coverage: 336/336 scheduled (100%) · registry 443/443 · open PRs 0 · open issues 1 (#2210 CI digest, 0 comments).
Quota start: core 4013, graphql 4991, search 30 (end core ~3975). No 403.

## Window sweep (created 11:00Z–14:00Z today, all 489 runs, 5 pages)
- 477 completed success, 2 skipped, 8 in_progress, **2 failures**:
  - `49102379549` ci-tests (pull_request) — 0 jobs, created==run_started_at => never started. PROVISIONAL_GREEN, platform startup fault, not a defect.
  - `49101301690` torontoevent-rapid-validation (schedule 11:00Z, ran 11:52Z) — REAL FTP flake: `##[error]two consecutive files failed all 3 attempts` for db_config.php + rapid_signal_engine.php at 12:00:32Z, exit 1. Next two hourly runs 49106865037 (12:00Z) and 49112688215 (13:00Z) SUCCESS => INTERMITTENT_UPSTREAM, recovered, keep watching.
- No mass-failure burst; no other reds in the window.

## Recovery verified by log (not just conclusion)
- **genome-daily-pipeline** `49108805963` (12:20Z) — 4/4 jobs success, both FTP deploy steps ("Deploy to findtorontoevents.ca", "Deploy to tdotevent.ca") success. Previously 8/10 fails on `FTPError 530 Login authentication failed`; now 3 consecutive greens (06:24Z/09:15Z/12:20Z). Credential/host issue resolved. Row verdict: NEEDS_ACTION -> DONE (sheet write owed, connector 404).
- **refresh-top-movies** `49111597108` (12:49Z) — green but MASKED: deploy step emits `##[warning]deploy-movieshows-all.yml is 'disabled_manually' ... no MovieShows deploy was triggered`. Top-movies data commits, deploy does not run. Prior HTTP 422 red replaced by a warning path. Verdict stays NEEDS_ACTION (MASKED/UPSTREAM disabled).

## Live state
- `db-sync-to-mirror` latest `49080065491` still FAIL (07:06Z) — REAL_DEFECT/KNOWN_OWNER_GAP, unchanged.
- `audit-dashboard` `49109166352` created 12:24Z, job started 13:25Z (61 min queue), still in_progress at 13:55Z — queue delay, not hung. Last completed run `49086741637` FAIL stands.
- `auto-shutdown-monitor` `49086571626` FAIL — BY_DESIGN.
- Greens: deploy-health-watchdog 49115908158, db-freshness-guardian 49113942248, alpha-engine-live 49110218440, quan-engine-live 49117402064, copy-trader-forward-test 49116502005, picks-now-live-pnl 49115155387, ci-tests 49109652953, actions-failure-guardian 49115073996 (new run 49117801801 in progress), swarm-sync-v2 49116536705, spike-scanner 49110396099, claude-gainer-ml-live 49110228533, stock-picks-writer 49116195524, weekly-filter 47764312717 (weekly, next due 12-14).

## Sheet
googledrive connector READ on 'GH ACtions'!A1:R5 -> 404 NOT_FOUND; sheet unreadable this tick. Owed cells (no write performed): genome-daily-pipeline H->DONE + note; refresh-top-movies G/H/R note; torontoevent-rapid-validation note; deploy-health-watchdog note (owner opencode-subq-savant-1.4, no overwrite).

Carry-forward: wsl-runner-manager MAX_PATH REAL_DEFECT; walkforward-gate / validation-gates non-enforcing.
No code pushed. Documents only.
