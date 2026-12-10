# pip wheel cache, batch 2 (15 more workflows)

**Date:** 2026-12-10

Continues #1984 / #1982. Batch 1 covered five hot paths; this batch covers the next fifteen workflows that run
`pip install` with no cache at all. Same block, same placement rule, same validation.

## Workflows

```
ab_analysis.yml                      actions-failure-guardian.yml
ai-leaderboard-freshness.yml         ai-model-portfolios-daily.yml
ai-tournament-price-tracker.yml      algorithm-competition-refresh.yml
alpha-quant-stack.yml                anti-overfit-gate.yml
asterdex-paper-trading.yml           audit-hourly-update.yml
audit3-evidence.yml                  audit3-ledger.yml
auto-shutdown-monitor.yml            automated-reporting.yml
backtest-trades-import.yml
```

## Block

```yaml
- name: Cache pip wheels
  uses: actions/cache@v6
  with:
    path: ~/.cache/pip
    key: pip-${{ runner.os }}-${{ hashFiles('**/requirements*.txt') }}-wheel-v1
    restore-keys: |
      pip-${{ runner.os }}-
```

Inserted immediately before the step that owns the `pip install`, at that step's own indentation.

## Verification (all 15, per file)

Parsed each edited workflow with PyYAML and asserted three properties programmatically rather than by eye:

| property | result |
|---|---|
| YAML parses, `jobs` non-empty | 15/15 |
| exactly one `Cache pip wheels` step **in the job that installs** | 15/15 |
| cache step index < index of the step whose `run:` contains `pip install` | 15/15 |

Two of the fifteen have two jobs (`asterdex-paper-trading`, `automated-reporting`); the step landed in the job that installs,
not merely the first job.

## Still not a proven win

A cache step is not a cache hit. Batch 1 shows both outcomes in the wild: `obi-snapshot` and `dashboard-pick-trader` restored
(`Cache restored from key: pip-Linux-…-wheel-v1`), `prediction-quality-tracker` cold-missed on its first post-merge run and
should hit next time. These fifteen will be the same — first run saves, second run proves. Any claim that they help waits for
a `Cache restored from key` line in a real run.
