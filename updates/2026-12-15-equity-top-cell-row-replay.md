# Row-level replay of the top EQUITY "proven" cell

Date: 2026-12-15. Author: buffy. Paper/research only. Read-only on the database.

## Why this was run

`/audit4` and `top_edges_per_class.json` report 88 proven EQUITY cells. The top one reads:

```
cell: trust=UNK & rr=RR>=2.0 & fam=mean_reversion
n=38  wins=37  wr=97.37%  pf=102.627  holdout_pass=true  bonferroni_pass=true
```

A profit factor of 102.6 is not a plausible edge. It is the shape you get when the loss side is almost empty. This replay pulls the 38 rows and looks at them one by one.

## What the 38 rows are

| Fact | Value |
|---|---|
| rows | 38 |
| AAPL LONG | **37** |
| TLT LONG (the only loss) | 1 |
| strategy | `vt_equity_two_day_rsi_reversal` (all 38) |
| source | `alpha_engine` (all 38) |
| distinct `created_at` | 37 |
| distinct `pnl_pct` | **5** |
| distinct `entry_price` | **6** |
| rows with an intrabar truth | **0** |

The 37 AAPL rows are one strategy re-firing on one symbol across 2026-10-15 to 2026-12-10. The recorded pnl takes only five values (2.0300, 1.5100, 0.0136, 0.0132, 1.3200) in blocks, and the entry price takes six values. So these are not 37 independent trades with 37 independent outcomes. They are repeated entries of the same setup on the same stock, each stamped with a fixed result.

## The arithmetic that produces PF 102.6

```
gross win  46.1820   (37 rows, mean +1.2482%)
gross loss  0.4500   (1 row: TLT -0.45%)
PF = 46.1820 / 0.4500 = 102.627
```

The entire loss side is one 0.45% loss on a bond ETF. Remove that single row and the profit factor is infinite. The cell passes the PF>=1.5 gate, the holdout gate and the Bonferroni gate on the strength of one small loss.

## The bigger problem: EQUITY has no intrabar truth at all

```
EQUITY closed rows in the 90d window: 248
rows with intrabar_pnl_pct:            0
```

Zero. So no EQUITY cell on the tag board can be checked against the honest intrabar measurement, and the page's EQUITY intrabar truth (n=434, PF 1.166) comes from `at_signal_outcomes`, a different table with a different row set. The 88 proven cells and the EQUITY intrabar truth are not measuring the same picks.

The pool is also concentrated: AAPL is 78 of the 248 EQUITY closed rows (31%), from one strategy.

## Why the dedupe did not catch this

The dedupe key is `(symbol, created_at, direction)`. These 37 rows have 37 distinct `created_at` values, so the key treats each daily re-entry as a distinct pick. The dedupe removed 72 rows across all classes and left `n_proven` at 88. It cannot collapse a repeated entry on the same symbol, because the entry time genuinely differs.

A key that would catch it is `(symbol, direction, strategy, entry_price)` - the same setup at the same price. On this cell that collapses 38 rows to 8.

## What this means for the page

The 88 EQUITY cells are nested cuts of a 248-row pool that is 31% one symbol, has zero intrabar coverage, and whose top cell rests on a single 0.45% loss. They are not 88 independent findings, and the top one is not evidence of an edge.

This does not change the page's headline verdict - EQUITY is FAIL on intrabar truth either way. It changes what the tag board is allowed to claim. The count `n_proven = 88` should not be read as 88 things that worked.

## What was not done

- No code change. The tag board still reports 88. Changing the identity key is a decision for the page owner, and it would move every class's count, not just EQUITY.
- The other 87 EQUITY cells were not replayed row by row. Only the top cell was.
- No intrabar re-resolution was attempted for the 248 EQUITY rows. That needs the resolver, which is a separate pipeline.

## Files

- `diag/replay_equity_cell.py`, `diag/replay_equity_deep.py` - the replay scripts (not committed as tooling)
- `diag/replay_equity_cell.json` - the 38 rows with their recorded and intrabar pnl
