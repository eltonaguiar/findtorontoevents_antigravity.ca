# Hourly paper lab — performance scorecard

Snapshot `2026-12-02T19:37:11.703860+00:00`  ·  paper only, no orders, no capital. **money_ready: false**

- Cycles emitted: **5** (2026-12-02T1701Z → 2026-12-02T1936Z)
- Picks: **62** total · **61** open · **1** closed
- Closed book: n=1 WR **100.0%** mean net **+0.644%** t=-- PF=--
- Cumulative P&L on $10,000/pick: **$+64.37** (+0.64% of one unit) · max drawdown **$+0.00**
- Exit mix: TP 1

## Family × class (the only buckets that may be judged)

| book | family | class | n | WR | mean net % | PF | t | verdict |
|---|---|---|---:|---:|---:|---:|---:|---|
| g1 | pattern | CRYPTO | 1 | 100.0 | +0.644 | -- | -- | **INSUFFICIENT** |

## Books under test

| book | geometry | hold | break-even WR | n | mean net % | verdict |
|---|---|---:|---:|---:|---:|---|
| g1 | TP 1×ATR / SL 2×ATR | 30 h | 66.7% | 1 | +0.644 | INSUFFICIENT |
| g2 (active) | TP 2×ATR / SL 1×ATR | 6 h | 33.3% | 0 | -- | INSUFFICIENT |

## Pooled by family and by class

| slice | n | WR | mean net % | PF | verdict |
|---|---:|---:|---:|---:|---|
| family:pattern | 1 | 100.0 | +0.644 | -- | INSUFFICIENT |
| class:CRYPTO | 1 | 100.0 | +0.644 | -- | INSUFFICIENT |

## Open book

- Open picks: **61** CRYPTO 7, EQUITY 34, FOREX 20
- Oldest open pick: **2.59 h** (each book exits on its own hold limit, so time exits start at first cohort + that book's hold)

## How to read this

- **INSUFFICIENT** below 30 closes is not a soft verdict: it is the refusal to call a coin-flip edge. Picks are correlated (same symbols, same hours), so the effective sample is smaller than n.
- **RETIRE** at 30+ closes with mean net ≤ 0 is pre-committed: kill the family, log the kill in `reports/hypothesis_registry.json`, stop paying its costs.
- **CANDIDATE** needs mean > 0 *and* t ≥ 2; even then it is a paper claim, not a promotion, and never capital.
- **g1** breaks even at a **66.7%** win rate before costs (TP 1×ATR / SL 2×ATR): a 55% hit rate cannot clear it, so that book tests its own break-even rather than the signal.
- **g2** breaks even at a **33.3%** win rate before costs (TP 2×ATR / SL 1×ATR): a 55% hit rate clears it, so that book can show the signal.

Provenance: `reports/hourly_edge_lab/{picks,resolved}.jsonl` → `performance.json` (this snapshot) → `performance_history.jsonl` (every snapshot).