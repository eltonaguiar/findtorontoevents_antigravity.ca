# 2026-12-04 — live PnL split guard and entry restatement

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
The same defect printed MBS as **+594.8%** (a 1:7 reverse split).

## What changed

- Added `MAX_PLAUSIBLE_MOVE_PCT = 50.0` and
  `HARD_QUARANTINE_MOVE_PCT = 200.0` in `tools/live_pnl_tracker.py`.
- For a **non-crypto** row whose raw point-to-point move exceeds 50%, fetch
  yfinance split history after the entry timestamp (`split_factor_after`).
- A known split (MTUM/QUAL 4.0, MBS 0.142857 reverse) is restated to post-split
  terms via `_apply_split_adjustment`: entry and TP/SL are divided by the split
  factor, then PnL is recomputed. Percent TP/SL distances are unchanged.
  - Published fields: `entry_price` (adjusted), `entry_price_original`,
    `split_factor`, `split_adjusted=True`,
    `price_source="yfinance (split-adjusted x4)"`.
  - MTUM **-10.1%**, QUAL **-2.5%**, MBS **-0.8%**; no longer quarantined.
- No split history available -> quarantine as `quarantined:implausible_move`.
- Known split with no restatement -> quarantine as
  `quarantined:split_suspected`.
- Move >200% -> quarantine regardless, which keeps a symbol collision from
  returning even when split history says factor 1.0.
- `CRYPTO` and `MEMECOIN` are exempt: a >50% token move is plausible and is not
  evidence of a split. PANW **+75.48%** has no split and remains published.

This is now an **entry restatement**, not only a quarantine. The DB keeps the
raw `entry_price`; only `current_price` / `current_pnl_pct` are updated, so the
adjusted return is published without rewriting historical entry records.

## Verification

- New test file: `tests/test_live_pnl_tracker.py` (**11 tests**).
- RED: collection failed with `ImportError: cannot import name _split_factor`
  before the implementation; adjustment tests also failed before
  `_apply_split_adjustment` existed.
- GREEN: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONUTF8=1 python3 -m pytest
  tests/test_live_pnl_tracker.py -q` -> `11 passed`.
- `python3 -m py_compile tools/live_pnl_tracker.py` -> exit 0.
- Read-only CLI (`python3 tools/live_pnl_tracker.py --summary`, no writes) after
  the fix: **182 open / 182 priced / avg -0.0%** (88 positive / 91 negative).
  - MTUM 4.0 -> entry 75.5225, **-10.1%**
  - QUAL 4.0 -> entry 56.0875, **-2.5%**
  - MBS 0.142857 -> entry 58.0650, **-0.8%**
  - PANW 1.0 -> **+75.48%** preserved
- No dashboard generator was run locally; paper only.

## Follow-up

- Add dividend adjustment for total-return PnL.
- Add a render/consumer check that accepts the new
  `entry_price_original` / `split_factor` / `split_adjusted` fields.
- Republish the picks-now aggregate after the next `--apply` run on the branch
  that owns the scheduler.

Branch: `deepseek/live-pnl-split-adjust-20261204`; PR #1386.

