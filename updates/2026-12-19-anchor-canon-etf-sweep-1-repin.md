# Anchor canon re-pin: ETF-SWEEP-1 after its row window advanced

## What was broken

`Strategy Exploration (Scheduled)` run `50523440742` failed the anchor gate with
`ETF-SWEEP-1 | MISMATCH | stored 8.6 | expected 9.0`. The freshly regenerated hub was
correct; the canon was stale.

The anchor's benchmark is SPY buy-and-hold annualised over the row's window, and the
window ends at the row's last exit. That exit moved past 2026-11-12 as the panel
advanced, so the same SPY series now spans a longer period that includes the
post-11-12 pullback. Recomputed from `docs/strategy_hub/class_benchmarks/SPY_1d.csv`:
9.04 at 2026-11-12 (the old pin), 8.78 at 2026-12-08, 8.6 at the current panel end.
The strategy still BEATS the benchmark (21.2 vs 8.6 annualised); only the baseline moved.

## What changed

- `tools/ci_anchor_gate.py`: the ETF-SWEEP-1 canon 9.0 -> 8.6, `AUTHORITY_CHANGED` 2026-12-19.
- `tools/anchor_canon.pin.json`: same value + date, with the window arithmetic recorded in `panel_basis`.
- `progress_strategy_review.md`: the "Current canon" line now says ETF-SWEEP-1 8.6 BEATS and the 2026-12-19 authority date.
- This file.

The review repo vendors the gate byte-for-byte (`tools/shared_modules_authority.json`), so it is re-vendored and re-pinned to this commit in the same change.

## How it was verified

- `anchor_prose_check.py` over every markdown file on main that mentions the anchor: 1 assertion
  disagreed before the prose edit, 0 after.
- `tests/test_anchor_canon_is_pinned.py`: 5 passed against the new gate + pin.
- The gate's canon banner prints `ETF-SWEEP-1 8.6 BEATS` with `AUTHORITY_CHANGED = 2026-12-19`.

## Why not fix the regen instead

Nothing is wrong with it: 8.6 is what the current window produces, reproduced independently
from the committed SPY panel. Re-pinning is the ratchet's documented outcome when the
underlying fact legitimately moves - it still forces this review to happen.
