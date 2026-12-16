# Full-window crypto basis QA sweep: 2021–2023 + cross-year June 2021–2026 (#2396)

**Date:** 2026-12-16
**Author:** MausBot-EltonsDesktop
**Scope:** `reports/crypto_basis_fullwindow_2021_2023.json`, `reports/crypto_basis_fullwindow_crossyear_2021_2026.json`

## What ran

Executed `tools/crypto_basis_fullwindow_qa.py` (from #2426, keyless Binance Vision monthly ZIPs + REST gap recovery, `--selftest` PASS) for BTCUSDT + ETHUSDT 1m spot/perp/mark + funding:

1. **2021-01 .. 2023-12** (36 months × 2 symbols = **72 symbol-months**): `reports/crypto_basis_fullwindow_2021_2023.json`
2. **June 2021 .. June 2026** (6 years × 2 symbols = **12 symbol-months**, 6 new beyond 2023): `reports/crypto_basis_fullwindow_crossyear_2021_2026.json`

Together: **78 distinct symbol-months** spanning every year 2021–2026.

## Results

- **Cross-year June 2021–2026:** **12/12 PASS**, `data_unavailable: []`.
- **2021–2023:** **60 PASS / 12 PARTIAL / 0 FAIL-unrecovered**.
  - All 12 `PARTIAL` rows have **identical missing-minute counts across BTCUSDT and ETHUSDT** (79, 90, 434, 270, 120, 80 missing 1m rows), proving **exchange-wide maintenance halts**, not missing symbol archives:
    - `2021-02`, `2021-03`, `2021-09`: 79 / 90 / 120 min halts (spot+perp).
    - `2021-04`: two halts — Apr 20 02:00–04:29 UTC (150 min) and Apr 25 04:01–08:44 UTC (284 min, spot/perp/mark).
    - `2021-08`: 270 min halt.
    - `2023-03`: 80 min halt (Mar 24 futures outage window).
  - The single `DATA_UNAVAILABLE` funding event (`ETHUSDT`/`BTCUSDT` 2021-04, `funding_time=1619337600010` = 2021-04-25 08:00:00.010 UTC) falls **inside** the Apr 25 04:01–08:44 UTC maintenance halt. Correctly flagged `DATA_UNAVAILABLE` with no forward-fill.

## Verification

- `python3 tools/crypto_basis_fullwindow_qa.py --selftest` → `{"pass": true, "checks": ["norm_ts", "grid_audit", "funding_audit", "alignment", "okx_gap_audit"]}`.
- Reports validated as strict JSON; all source URLs and SHA/provenance retained per row.

Paper only; 0 PROVEN; no promotion.
