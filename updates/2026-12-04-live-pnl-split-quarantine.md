# 2026-12-04 — live PnL split guard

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

- Added `MAX_PLAUSIBLE_MOVE_PCT = 50.0` and
  `HARD_QUARANTINE_MOVE_PCT = 200.0` in `tools/live_pnl_tracker.py`.
- For a **non-crypto** row whose point-to-point move exceeds 50%, the tracker
  asks yfinance for split history after the entry timestamp (`split_factor_after`).
  - Known split (ratio != 1, e.g. 4.0 for MTUM/QUAL): publish
    `price_source="quarantined:split_suspected"`, `current_price=None`,
    `pnl_pct=None`, plus `split_factor`.
  - No split history available: quarantine as `quarantined:implausible_move`.
  - Split history says no split (factor 1.0): trust the move. This is why PANW
    +75.48% is still published; a blanket 50% guard would have hidden a real
    five-month gain.
  - Any move above 200% is quarantined regardless of split history, which keeps
    the `MBS` symbol-collision case from returning.
- `CRYPTO` and `MEMECOIN` are exempt: a >50% token move is plausible and is not
  evidence of a split. This keeps the live crypto book markable.

This is a **quarantine**, not a split adjustment. It is deliberately conservative
when corporate-action data is missing, but it does not hide a real move when
yfinance confirms there was no split.

## Verification

- New test file: `tests/test_live_pnl_tracker.py` (7 tests).
- RED: collection failed with `ImportError: cannot import name _split_factor`
  before the implementation.
- GREEN: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONUTF8=1 python3 -m pytest
  tests/test_live_pnl_tracker.py -q` -> `7 passed`.
- `python3 -m py_compile tools/live_pnl_tracker.py` -> exit 0.
- End-to-end on the current artifact (`generated_at 2026-12-03T23:30:21Z`):
  `MTUM` split factor 4.0 -> quarantine, `QUAL` 4.0 -> quarantine,
  `PANW` 1.0 -> not quarantined, `MBS` 1:7 reverse split -> quarantine.
- Read-only CLI run (`python3 tools/live_pnl_tracker.py --summary`, no writes):
  182 open picks / 179 priced / avg **+0.07%**; ETF avg **-1.38%** after the
  three split names left the priced set. No dashboard generator was run locally.

## Follow-up

- Adjust the entry price by the split factor and publish the corrected return
  (MTUM -10.72%, QUAL -3.22%) instead of quarantining the row.
- Add dividend adjustment for total-return PnL.
- Republish the picks-now aggregate after the next `--apply` run on the branch
  that owns the scheduler.

Branch: `deepseek/live-pnl-split-adjust-20261204` (local only; not pushed).
