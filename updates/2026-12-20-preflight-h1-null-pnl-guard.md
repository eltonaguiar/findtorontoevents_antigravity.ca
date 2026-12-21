# 2026-12-20 - Preflight H1 counted by-design unmeasurable NULL-pnl rows

## What was broken
`tools/loop_preflight.py` H1 counted EVERY terminal row with `pnl_pct IS NULL`
(`status IN ('TP_HIT','SL_HIT','LOST','TIME_EXIT')`) and blocked above 200.
The resolver honesty fix (2026-10-18, `universal_pick_resolver.py`) deliberately
converts fabricated "flat 0%" closes - the ones whose `exit_price` equals
`entry_price` because no live price existed - to `pnl_pct = NULL`. Those rows
are unmeasurable BY DESIGN, so the guard was permanently red on honest data:
measured 2026-12-20 in `trading_picks`: 2,160 terminal NULLs
= 1,944 `exit_price == entry_price` (unmeasurable)
+ 131 no exit price
+ 85 with a genuine exit difference (mostly implausible-scale prices such as
  `ZW=F` 584.5 -> 12.07 or `DOTUSDT` 0.855 -> 1918; `LINKUSDT` TP_HIT
  294.30 -> 300.09 on 2026-12-19 is the one plausible missing pnl).

## What changed
`tools/loop_preflight.py` H1 query now counts only measurable-but-missing pnl
(`pnl_pct IS NULL AND exit_price IS NOT NULL AND entry_price IS NOT NULL AND
ABS(exit_price - entry_price) > 1e-9`), and the failure message reports how
many unmeasurable rows were excluded. The 200 threshold is unchanged.

## How it was verified
Same live DB, same code path (`--asset-class EQUITY --family PEAD --stage replay`):
- old metric: 2,160 > 200 -> H1 BLOCKED
- new metric: 85 <= 200 -> H1 passes (remaining block is an unrelated,
  pre-existing PREREG finding: `PEAD` lacks a falsification clause, M-107)
- the 7d dup-rate warning (71%) still fires as before.
- `tests/test_loop_preflight_h1_null_pnl.py` (added 2026-12-21, database-free,
  stubbed `pymysql` cursor): H1 passes when every terminal NULL is an
  unmeasurable `exit==entry` or no-exit-price row; H1 is blocked at 201
  measurable rows and at exactly 200 is not blocked; the block message names
  the excluded row counts. `pytest tests/test_loop_preflight_h1_null_pnl.py -q`
  -> 4 passed.
