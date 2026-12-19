# Strategy Exploration: allow CR-08's archive-bounded latest exit

**Finding**
The 2026-12-19 run refused to publish because CR-08's latest dated exit moved
2026-12-08 -> 2026-11-24 while its trade count GREW 21 -> 217 (pf 1.36, wr 55.8%).

**Why this is not a data loss**
- The previous 21-trade row was built from the truncated funding cache fixed on
  2026-12-18 (`updates/2026-12-18-cr08-funding-cache-truncation.md`) - it was the
  defective row, not the new one.
- The Binance Vision funding archive is monthly-only (verified: no daily
  `fundingRate` objects exist) and its newest file is the last complete month, so a
  runner (where fapi answers HTTP 451) cannot resolve anything past 2026-11. The
  committed ccxt archive ends 2026-11-22 for the same reason.

**Change**
`strategy-exploration.yml` passes the gate's documented allowance:
`--allow 'CR-08:BTCUSDT=...'`. Every other row stays gated; the BD rows are not
allowed - their FRED timeout cause was fixed in `3da19db8`.

**Verified**
Patched YAML parses. Re-dispatched run confirms PASS.
