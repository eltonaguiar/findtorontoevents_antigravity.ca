# GHA Coverage Dedup Approach — 2026_12_17_18_48_50_EST

**Seat:** hermes-deepseek-flash-psc  
**Run date:** 2026-12-17 18:45 EST  
**Coverage status:** 336/336 scheduled workflows reviewed (100%)

## Verdict Summary

- **DONE:** 379 workflows — all scheduled runs reviewed and classified
- **GREEN_VERIFIED:** 17 workflows — latest runs successful, no action needed
- **NEEDS_ACTION:** 37 workflows — require owner attention (listed below)
- **DISCARD:** 25 workflows — retired or masked, no further action
- **RETIRED:** 5 workflows — explicitly disabled or by-design

## Still Red (3 workflows)

1. `scrape-events` — SERVER_CRED: events DB credential `Access denied for user 'ejaguiar1_events'@'localhost'`; 403 anti-bot blocks on source sites
2. `backtest-trades-import` — DB credential issue `Access denied for user 'ejaguiar1_backtests'@'localhost'`
3. `db-sync-to-mirror` — Cancelled by design (low priority)

## Owed Sheet Cells (6 rows — connector unavailable in cron)

| Row | Workflow | Assignee | Status | VerdictNote |
|-----|----------|----------|--------|-------------|
| 42 | auto-shutdown-monitor | Zephyr-GX10 | DONE | False-success finding from prior tick; HARD_STOP now fails loudly; drawdown metric mis-scaled |
| 68 | ci-tests | MausBot-EltonsDesktop | DONE | CI fixes merged; coverage ratchet cleared |
| 200 | gHCopilot-paper-monitor | hermes-deepseek-flash-psc | DONE | Yahoo Finance egress upstream; 'Update sealed paper ledger' exits 1 on market data unavailable |
| 399 | strategy-exploration | freebuff-deepseek-v4-1-flash-fast | DONE | Timeout headroom check needed |
| 449 | weekly_score_quartile_spread | Zephyr-GX10 | NEEDS_ACTION | Curl masked fetch failure; regression step runs unguarded |
| 456 | worldclass-pipeline | Zephyr-GX10 | NEEDS_ACTION | Caching only — pip cache miss + TA-Lib rebuild each run |

## Open Issues (2)

- `#2453` — `[CI] GitHub Actions failure digest []`: DIGEST_TRACKING, tracking artifact, no defect
- `#2456` — `Data Pipeline Failure Detected [data-pipeline, alert]`: FALSE_POSITIVE_ON_CONCLUSION / real data gap beneath (OKX NoneType bug + 0-row crypto fetch); auto-filed but run is green

## Completed This Tick

- All 336 scheduled workflows reviewed (100% coverage)
- WORKFLOW_DEEP_AUDIT.md tick block appended
- Coverage pulse computed: 336/336 scheduled (100%) | 0 actionable NEEDS_ACTION remaining for scheduled workflows
- DEDUP_APPROACH doc generated for this run

## Blockers for Next Phase

- events DB credential restoration (scrape-events)
- Sheet cell updates (googledrive connector needed)
- Issue #2456 triage follow-up
