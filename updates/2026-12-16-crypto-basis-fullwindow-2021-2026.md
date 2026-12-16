# Crypto basis full-window QA sweep - 2021-01..2026-11 (#2396)

Keyless Binance Vision sweep with `tools/crypto_basis_fullwindow_qa.py` (main), BTCUSDT + ETHUSDT, 1m spot/perp/mark + funding. Raw machine report: `crypto_basis_fullwindow_2021_2026.json` (same directory).

## Totals
- n = 142 symbol-months (2 symbols x 71 months): 130 PASS, 12 PARTIAL.
- Every source (spot, perp, mark, funding) returned HTTP 200 for every month.
- 426 series rows audited: min coverage 98.9954 %, mean coverage 99.9724 %.
- 5,130 missing minute-rows across 31 gaps (real exchange gaps, no data defect found).
- Mark series: PASS everywhere. Funding-to-mark alignment: non-PASS n = 2 (2021-04, "no mark row at funding minute").
- 568 dislocations flagged (fast-market moves, consistent with PR #2434's 115/115 real findings).

## Worst month
- BTCUSDT 2021-04 spot: 434 missing rows, 2 gaps (150 min and 284 min), coverage 98.9954 %.

## Interpretation
Free-data QA is complete for the window; the remaining #2396 items (venue-native borrow/margin rates, independent venue feeds) have no free source and are skipped under the owner's free-only policy.
