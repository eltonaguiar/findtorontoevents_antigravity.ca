# pip wheel cache, batch 3 (20 more workflows)

**Date:** 2026-12-10 — continues #1984 (#1982 = 5, #2011 = 15, this = 20, total **40 of 176**).

Candidates were re-derived from the post-batch-2 tree rather than reusing the old list: every `.github/workflows/*.yml` containing
`pip install` / `pip3 install` / `python -m pip install` and **no** `actions/cache` and **no** `cache: pip`.

## Workflows

```
battleground-mass-backtest-part2.yml   battleground-mass-backtest.yml
beta-portfolio-refresh.yml             bond-agent.yml
breakout-arena.yml                     bt-backtest-trades-sync.yml
buy-now-analysis.yml                   cftc-cot-refresh.yml
clean-ledger-v2-rebuild.yml            clear-channel-command.yml
closed-picks-command.yml               coinglass-scanner.yml
commodities-agent.yml                  conviction-picks.yml
copy-trade-forward-test.yml            copytrader-tracker.yml
cross-db-audit.yml                     crypto-intraday-sim.yml
crypto-smart-picks.yml                 daily-feed-summary.yml
```

## Verification (20/20)

Programmatic, per file: PyYAML parse with non-empty `jobs`; exactly one `Cache pip wheels` step; and its index precedes the step
whose `run:` contains the pip install. All three properties hold for all twenty — no eyeballing.

## What this does and does not prove

Configuration only. A cache step is a hypothesis until a run prints `Cache restored from key`. From batch 1: two workflows hit on their
second run, one cold-missed on the first (expected — the cache is written at the end of that run), and one restores setup-python's
own dependency-file cache rather than this wheel cache.

This batch touches two operationally important workflows (`cross-db-audit`, `crypto-intraday-sim` at a 30-minute cadence). The added
step is a restore attempt plus an upload at the end; it changes no logic and no exit codes.
