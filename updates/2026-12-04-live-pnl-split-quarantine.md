# 2026-12-04 — live PnL split-corruption quarantine

## What was broken

`tools/live_pnl_tracker.py` trusted the yfinance close for every non-BOND asset.
Only a BOND move above 100% was quarantined (the `MBS` symbol-resolution
collision). On 2026-12-04 the picks-now book showed two 4:1 ETF splits as
single-day losses:

| symbol | entry | displayed close | displayed PnL | split-adjusted PnL |
|---|---:|---:|---:|---:|
| MTUM | 302.09 | 67.4299 | **-77.68%** | -10.72% |
| QUAL | 224.35 | 54.28 | **-75.81%** | -3.22% |

That dragged the aggregate from roughly -0.35% (corrected) to -1.12%
(displayed) and kept the hourly QA gate red. A 4:1 split is not a 75% loss.

## What changed

- Added `MAX_PLAUSIBLE_MOVE_PCT = 50.0` and `_should_quarantine()` in
  `tools/live_pnl_tracker.py`.
- Any **non-crypto** row whose point-to-point move exceeds +/-50% is published
  as `quarantined:implausible_move` with `current_price=None` and `pnl_pct=None`,
  instead of validating a split/collision/bad quote as a return.
- `CRYPTO` and `MEMECOIN` are exempt: a >50% token move is plausible and is not
  evidence of a split. This keeps the live crypto book markable.
- The old BOND >100% special case is subsumed by the general guard.

This is deliberately a **quarantine**, not a split adjustment. It is
conservative: a real >50% non-crypto move also gets quarantined rather than
published. That is the right trade for a paper book until split-factor
adjustment and dividend handling are implemented.

## Verification

- New test file: `tests/test_live_pnl_tracker.py` (5 tests).
- RED: collection failed with `ImportError: cannot import name _should_quarantine`
  before the implementation.
- GREEN: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONUTF8=1 python3 -m pytest
  tests/test_live_pnl_tracker.py -q` -> `5 passed`.
- `python3 -m py_compile tools/live_pnl_tracker.py` -> exit 0.
- No dashboard generator was run locally.

## Follow-up

- Add split-factor adjustment (`yfinance` split history) so the corrected entry
  is shown, not just quarantined.
- Add dividend adjustment for total-return PnL.
- Republish the picks-now aggregate after the next `--apply` run on the branch
  that owns the scheduler.

Branch: `deepseek/live-pnl-split-adjust-20261204` (local only; not pushed).
