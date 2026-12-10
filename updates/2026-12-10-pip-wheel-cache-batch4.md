# pip wheel cache, batch 4 (20 more workflows)

**Date:** 2026-12-10 — continues #1984. Totals now #1982 (5) + #2011 (15) + #2012 (20) + this (20) = **60 of 176**.

Candidates re-derived from the post-batch-3 tree (pip install, no `actions/cache`, no `cache: pip`): 136 remained, 20 taken, 116 left.

## Workflows

```
daily-prices-yf-refresh.yml   daily_runs.yml                darwin-evolution.yml
data-pipeline-test.yml        db-credentials-test.yml       deploy-vetted-picks.yml
dynamic-universe.yml          edge-decay-check.yml          eq-forward-tracker.yml
equities-agent.yml            etf-agent.yml                 etf-forward-tracker.yml
etf-trend-forward-month-end.yml   f821-gate.yml             fast-stocks-competition.yml
fc-crypto-pro.yml             feed-health.yml               forex-agent.yml
forex-smart-picks.yml         forward-benchmark-ledger.yml
```

## Verification

20/20 programmatic: YAML parses with a non-empty `jobs` map; exactly one `Cache pip wheels` step; its index precedes the step whose
`run:` contains the install. Same three assertions as batches 2 and 3.

## First real evidence that these caches work (batch 3)

`crypto-intraday-sim` run 48545575755 (12:26Z, sha `703e29a7`, i.e. *with* the new step) logged:

```
Cache restored from key: pip-Linux-2c82ba415c0d7bd16616a996eb1b884a441af3ef423de2dbb4ea5c68dd2616f0-wheel-v1
```

A **hit on its first run**, not a cold miss. That is not luck: the key is `pip-${runner.os}-${hashFiles('**/requirements*.txt')}-wheel-v1`, so
every workflow that hashes the same requirements files shares **one** wheel cache. The earliest adopter populates it and everyone after hits.
`prediction-quality-tracker`'s cold miss yesterday was simply before anything had populated the key.

That also means the marginal benefit of each additional adopter is the *hit*, which is now demonstrated rather than assumed.
