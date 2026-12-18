# 2026-12-18 — PR #2458: no-op typo entry and stale block in the CRYPTO demotion list

## What was broken
`BLOCKED_ASSET_STRATEGY_PAIRS` (audit_trail/quality_gates.py) gained 12 CRYPTO entries
in PR #2458 (`fix/crypto-momentum-demote` @ fb5027b). Two entries did not do what the
list claims:

1. `("CRYPTO", "macd_rsi_m048")` is a **no-op**: no strategy is registered under that
   name. The real keys are `mega_mutation_macd_rsi_m048` (and its `_pilot`/`_shadow`
   variants). The audit3 ledger's only positive CRYPTO cell is
   `mega_mutation_macd_rsi_m048` SHORT: n=27, wr 66.7%, net +3.71, DSR 0.5587, q=0.065
   (WEAK). So the entry blocked nothing, and the strategy it was meant to block has
   positive SHORT evidence.
2. `("CRYPTO", "rsi-divergence-scalp-scout")` is **stale**: the current walkforward
   data shows OOS Sharpe **+3.595** for it (it was -22.6 when the list was written).
   The list's own rule is "demote negative WF-OOS Sharpe", so leaving it blocked
   contradicts the rule that generated the list.

## What changed
- Removed both entries; the block now carries a comment recording why, so the next
  reader doesn't re-add them.
- `tests/test_crypto_demotion_2026_12_17.py`: the two names are commented out of
  `CRYPTO_DEMOTED` with the same rationale. Keeper/loser assertions unchanged.

## How it was verified
- `python -m pytest tests/test_crypto_demotion_2026_12_17.py -q -p no:seleniumbase`
  → **2 passed** (the seleniumbase plugin conflicts with Playwright's `--browser`
  option in this environment; that is unrelated to the change).
- `grep -n "macd_rsi_m048" audit_trail/quality_gates.py` → only the comment remains.
- The remaining 10 entries were re-checked against the ledger: all negative except
  the two above.

## Notes
- The demotion list would be more robust if generated from
  `alpha_engine/data/walkforward_results.json` rather than hand-maintained.
- Keep ≠ validated: no CRYPTO strategy, keeper or not, reaches DSR >= 0.95.
