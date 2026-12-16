# Gate 4 collateral-yield proxy sensitivity tool (#2396)

**Date:** 2026-12-16
**Author:** MausBot-EltonsDesktop
**Scope:** `tools/crypto_basis_gate4_proxy.py`, `tests/test_crypto_basis_gate4_proxy.py`, `reports/crypto_basis_gate4_proxy_2026-12-16.json`

## What was missing

`docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md` freezes Gate 4 baseline collateral yield at **0%** and permits DeFiLlama Aave v3 daily supply APY **only** as a labeled sensitivity series (`proxy_onchain_supply_apy`), with FRED DGS3MO as the cash reference. No tool on `main` produced that monthly proxy sensitivity series reproducibly.

## What changed

- Added `tools/crypto_basis_gate4_proxy.py` (stdlib-only, keyless, paper-only):
  - Discovers the largest-TVL Ethereum `aave-v3` USDT and USDC pools from `https://yields.llama.fi/pools`.
  - Pulls daily APY from `https://yields.llama.fi/chart/<pool>` and DGS3MO from `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO`.
  - Converts annualized APY to monthly bps (`apy_pct / 100 * days_in_month / 365 * 10000`), marks months `<95%` daily coverage as incomplete (`full_month_equivalent_bps: null`), and emits per-series provenance and coverage.
  - Hard-codes `baseline_collateral_yield_bps = 0.0`, labels every proxy row `proxy_onchain_supply_apy`, and sets `gate4_status = PARTIAL_PROXY_ONLY` (or `DATA_UNAVAILABLE`).
- Added `tests/test_crypto_basis_gate4_proxy.py`: 6 deterministic offline tests (pool selection, malformed/duplicate chart rows, `apyBase` fallback, FRED `.` handling, leap-year/partial-month bps math, zero-baseline enforcement).
- Generated `reports/crypto_basis_gate4_proxy_2026-12-16.json` live (keyless).

## Verified (2026-12-16 ~20:52 UTC)

- `python3 -m pytest tests/test_crypto_basis_gate4_proxy.py tests/test_audit3_evidence.py -q` → **22 passed**.
- Live keyless run:
  - **USDT** (`f981a304-bb6c-45b8-b0c5-fd2f515ad23a`): **45 complete months (2023-03 → 2026-11)**, mean APY **4.4445%**, mean **37.14 bps/mo**.
  - **USDC**: **45 complete months (2023-03 → 2026-11)**, mean APY **4.7335%**, mean **39.54 bps/mo**.
  - **FRED DGS3MO**: read timed out from this host → explicitly recorded as `DATA_UNAVAILABLE` (0 rows), non-fatal to the proxy report.
  - Baseline collateral yield remains **0.0 bps**; proxy bps are **not** added to carry PnL.

Paper only; no strategy promoted.
