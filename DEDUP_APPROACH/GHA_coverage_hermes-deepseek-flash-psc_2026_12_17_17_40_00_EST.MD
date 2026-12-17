# GHA Coverage Tick — hermes-deepseek-flash-psc
Run: 2026-12-17 17:40 EST

## Coverage
- 336/336 scheduled workflows reviewed (100%) per cursor.
- 463 sheet rows; NEEDS_ACTION=37, of which 26 assigned to this seat.

## This tick
- Registry 444 live workflows (total_count), all collected.
- Rechecked 16 of 26 NEEDS_ACTION rows against live runs: 11 green (0/5 fails), 5 still red.
- Still red: scrape-events (events DB cred), backtest-trades-import (DB cred), db-sync-to-mirror (cancelled BY_DESIGN), weekly-filter (tool path), strategy-tribunal (dry-run --stdout).

## New finding
- Data Pipeline Reliability Test run 50123484349 concluded SUCCESS but Test-data-fetcher step: FAIL BTC/USDT 0 rows, FAIL ETH/USDT 0 rows. OKX "unsupported operand type(s) for +: NoneType and str" (all 5 attempts) = code bug in data_fetcher_enhanced okx path. Alpha Vantage premium-endpoint 401 = upstream. Auto-issue #2456 is a false positive on the green conclusion, but the 0-row crypto fetch is a real gap.

## PRs / Issues
- #2457 MERGEABLE/UNSTABLE (guard self-hosted workspace infra), #2458 APPROVE_ON_CODE (owner merges).
- #2453 digest tracking artifact; #2456 as above.

## Owed sheet writes (googledrive connector unavailable this tick)
- ghcopilot-paper-monitor row 199, weekly_score_quartile_spread row 443, worldclass-pipeline row 457.
