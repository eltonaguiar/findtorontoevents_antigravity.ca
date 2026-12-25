# GHA quality framework (Q1-Q10)

- workflows scanned: 434 (parse errors: 0)
- aggregate score: 98.9/100
- blocking violations: 0
- runtime signals merged: True

## Findings by rule

| Rule | Name | Severity | Count |
|---|---|---|---|
| Q1 | cron-stampede | P2 | 59 |
| Q2 | unpinned-action | P1 | 0 |
| Q3 | write-all-default | P1 | 0 |
| Q4 | self-push-without-skip-ci | P2 | 4 |
| Q5 | duplicate-producer | P0 | 0 |
| Q6 | orphan-artifact | P2 | 84 |
| Q7 | silent-failure | P0 | 0 |
| Q8 | missing-timeout | P1 | 0 |
| Q9 | secret-sprawl | P2 | 16 |
| Q10 | dead-schedule | P2 | 27 |
| Q13 | outcome-ref-unresolved | P1 | 0 |
| Q12 | schedule-string-drift | P1 | 0 |
| Q11 | dispatch-default-shadows-var | P2 | 1 |

## Blocking findings

_None._

## Lowest-scoring workflows

| Workflow | Score |
|---|---|
| Verified pilot daily | 82 |
| Polymarket Prediction Market Signals (Multi-Asset) | 85 |
| ALPHA ENGINE - Live Autonomous Scanner | 88 |
| Auto-Shutdown Source Monitor | 90 |
| FINDTORONTOEVENTS.CA Database Backups | 90 |
| DB Sync: findtorontoevents.ca  torontoevent.net | 90 |
| Deploy findtorontoevents.ca core site | 90 |
| Ops - retire oversized docroot files (dry-run by default) | 90 |
| Ops - htaccess audit (read-only) | 90 |
| Secret rotation check (declared expiry) | 90 |
| Statistical Rigor Validation - Thousands of Signals | 90 |
| Workflow lint (actionlint) | 90 |
| Audit Impact Tracker | 91 |
| Claude Code Gainer ML Tracker | 91 |
| Cross-System Signal Aggregator | 91 |

## Advisory findings (P2)

- Q1 (repo): 12 workflows share cron minute :1
- Q1 (repo): 6 workflows share cron minute :10
- Q1 (repo): 7 workflows share cron minute :11
- Q1 (repo): 7 workflows share cron minute :12
- Q1 (repo): 6 workflows share cron minute :13
- Q1 (repo): 10 workflows share cron minute :14
- Q1 (repo): 5 workflows share cron minute :15
- Q1 (repo): 3 workflows share cron minute :16
- Q1 (repo): 9 workflows share cron minute :17
- Q1 (repo): 4 workflows share cron minute :18
- Q1 (repo): 6 workflows share cron minute :19
- Q1 (repo): 10 workflows share cron minute :2
- Q1 (repo): 8 workflows share cron minute :20
- Q1 (repo): 3 workflows share cron minute :21
- Q1 (repo): 7 workflows share cron minute :22
- Q1 (repo): 8 workflows share cron minute :23
- Q1 (repo): 5 workflows share cron minute :24
- Q1 (repo): 6 workflows share cron minute :25
- Q1 (repo): 5 workflows share cron minute :26
- Q1 (repo): 4 workflows share cron minute :27
- Q1 (repo): 3 workflows share cron minute :28
- Q1 (repo): 9 workflows share cron minute :29
- Q1 (repo): 12 workflows share cron minute :3
- Q1 (repo): 6 workflows share cron minute :30
- Q1 (repo): 4 workflows share cron minute :31
- Q1 (repo): 5 workflows share cron minute :32
- Q1 (repo): 6 workflows share cron minute :33
- Q1 (repo): 8 workflows share cron minute :34
- Q1 (repo): 2 workflows share cron minute :34,4
- Q1 (repo): 12 workflows share cron minute :35
- Q1 (repo): 3 workflows share cron minute :36
- Q1 (repo): 5 workflows share cron minute :37
- Q1 (repo): 3 workflows share cron minute :38
- Q1 (repo): 4 workflows share cron minute :39
- Q1 (repo): 5 workflows share cron minute :4
- Q1 (repo): 9 workflows share cron minute :40
- Q1 (repo): 14 workflows share cron minute :41
- Q1 (repo): 7 workflows share cron minute :42
- Q1 (repo): 13 workflows share cron minute :43
- Q1 (repo): 3 workflows share cron minute :44
