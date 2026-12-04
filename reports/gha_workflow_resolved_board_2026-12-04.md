# GHA resolved board — 2026-12-04 (theorylab)

Last refresh: 2026-12-04T04:16Z (post pack #1392-#1396 closed + QA/audit monitor)

## Landed this session

| PR | Topic | State |
|---|---|---|
| #1387 | CT visibility / commit contention | MERGED |
| #1390 | Discord / ETF safe_commit / Optimize perms | MERGED |
| #1392 | S0 Audit + CT portfolio unmask | MERGED |
| #1393 | Rise of Claw S2 critical-pack `::warning` | MERGED |
| #1394 | CT freshness watchdog + 900s commit budget | MERGED |
| #1395 | CI `npm ci` ECONNRESET retries | MERGED |
| #1396 | Docs: CI Tests soft-green + #1380 path filter note | MERGED |

## Watch / monitor (no open fix PR)

| Workflow | Status |
|---|---|
| Regime Terminal | recent SUCCESS — monitor |
| Kalshi snapshot | latest SUCCESS (older fail `47175552892`) |
| ALPHA ENGINE Live | recent SUCCESS — monitor |
| QA Market Validation | last 5 SUCCESS (incl. `47258648507`) — monitor push contention only |
| Unified Audit Dashboard | `47240026561` SUCCESS; newer run `47258371671` in_progress at refresh — monitor |

## Closed as intentional / already fixed

| Item | Note |
|---|---|
| Sports / Battle / AI Tournament | `disabled_manually` / commented cron |
| #1380 CI Tests path gap | `trading_scan/**/*.py` (+ copy_trader_intel) on main |
| CI Tests known-drift collect=0 | accepted soft-green (payload-gated); gating suite separate |

## Blockers

- None for theorylab soft-mask pack. Prefer light `gh` use — core quota burned hard earlier this session.
