# #2396 full-window crypto basis QA (paper only, 2026-12-16)

**Tool:** `tools/crypto_basis_fullwindow_qa.py` (new). **Paper-only, keyless. No capital.**

## What it adds over `tools/crypto_basis_gate_qa.py` (merged in #2412)

- `_norm_ts`: Binance Vision ZIP timestamps are sometimes **microseconds**
  (observed in the 2026-06 spot ZIP: `1780272000000000`). The merged parser
  reads them as-is and reports a false 0 % coverage. The new tool normalises
  to milliseconds before the grid audit.
- Per symbol x month x dataset (spot / perp / mark): expected rows, fetched
  rows, missing rows, duplicate count, gap ranges (start, end, minutes),
  timestamp-delta distribution, coverage %, status `PASS | PARTIAL | FAIL |
  UNVERIFIED | DATA_UNAVAILABLE`.
- Funding audit: expected events from the observed 8h schedule, missing
  events and their timestamps.
- Funding-to-mark alignment: per-event |funding_time - mark_minute| delta
  histogram (not one average), unmatched events.
- Provenance per row: `venue`, `instrument`, `dataset`, source URL (spot and
  perp always from separate endpoints/feeds; never derived from each other).
- **2026-06-29 mark gap** (seen in `2026-06` for BTC and ETH):
  1. Gap detected: `gaps[0] = {start 1782691200000, end 1782777540000, minutes 1440}`
     (one full day).
  2. Recovery attempt: Binance public `fapi/v1/markPriceKlines` for that
     window. Result: 1,441 rows in 2 pages; cross-check against the archive's
     own mark minute (overlap 1 min) gives max relative difference `0.0` ->
     trusted, gap filled. `recovered: true`.
  3. If recovery is not trusted or fails, the row stays `DATA_UNAVAILABLE`
     and the affected funding events are listed under `data_unavailable`.
     Never forward-filled.
- OKX pagination QA: `history-candles` with the `after` cursor, per-page log,
  gap audit against the month grid. `--okx-bounded N` walks N pages from the
  newest timestamps backwards (bounded; contiguous-window result).
  `--okx-probe` walks a whole month (needs ~446 pages at 100/page).
- Unpublished current month (all four Vision ZIPs 404, e.g. 2026-12) is
  `DATA_UNAVAILABLE`, not FAIL.

## Verified (2026-12-16)

- `python tools/crypto_basis_fullwindow_qa.py --selftest` -> `{"pass": true,
  "checks": ["norm_ts","grid_audit","funding_audit","alignment","okx_gap_audit"]}`.
- `--symbols BTCUSDT ETHUSDT --months 2026-06` -> both **PASS**; spot/perp/mark
  100 %, funding 90/90, alignment 90/90, mark gap recovered with cross-check
  max_rel_diff 0.0. Report: `reports/crypto_basis_fullwindow_2026-06.json`.
- `--symbols BTCUSDT ETHUSDT --months 2024-01` -> both **PASS**, 100 %.
  Report: `reports/crypto_basis_fullwindow_2024-01.json`.
- `--symbols BTCUSDT ETHUSDT --months 2026-06 2024-01` -> 4 rows PASS.
  Report: `reports/crypto_basis_fullwindow_sample.json`.
- BTC 2026-01..2026-12 (12 months): 11 PASS, 2026-12 `DATA_UNAVAILABLE`
  (archive not published yet).
- ETH 2025-05 -> PASS.
- OKX bounded probe (3 pages, 300 x 1m): BTC-USDT and BTC-USDT-SWAP both
  PASS, 0 gaps in the 300-minute window.
- OKX whole-month probe at 20 pages -> only 2,000 rows (4.6 %); status FAIL,
  which is correct for a partial page walk (needs ~446 pages).

## Disk cache (added 2026-12-16)

`--cache-dir DIR` stores each fetched Binance Vision ZIP once, keyed by file
name, and marks `sources.<feed>.cached = true` on reuse. A rerun (or a resumed
run after a timeout) does not re-download. The cache is local only; derived
summaries are the committed artefacts. Checked: second run of BTCUSDT 2024-01
returned all four feeds with `cached: true` and the same PASS result.

## Dislocation classification (added 2026-12-16)

`dislocations` per row: count and class of mark-vs-perp rows above 0.5 %
(`PERP_ANOMALY` = perp close > 2 % from spot; `HIGH_VOL` = minute range > 5 %
of mark; `UNCLASSIFIED` otherwise), first 50 rows listed. A divergence is a
flag, not a join failure. Sample: 2024-01 BTC 4 (all UNCLASSIFIED), ETH 2
(1 PERP_ANOMALY, 1 UNCLASSIFIED); 2026-06 both 0.

## Not done here

- The full 2021-01..2026-11 BTC+ETH run (142 symbol-months, about 6 s per
  month -> ~15 min) was not executed in this session. One-off:
  `python tools/crypto_basis_fullwindow_qa.py --symbols BTCUSDT ETHUSDT
  --start 2021-01 --end 2026-11 --out reports/crypto_basis_fullwindow_2021_2026.json`.
- OKX full-month verification (needs the full page count).
- Gate 4 stays policy-only (0 % baseline + flagged proxies). No measured
  venue borrow history exists.
