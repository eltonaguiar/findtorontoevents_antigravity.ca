# Keyless DeFiLlama Gate 4 collateral-yield fetcher (#2396)

**Date:** 2026-12-16
**Scope:** `tools/fetch_defillama_collateral_yield.py`, `tests/test_fetch_defillama_collateral_yield.py`
**Status:** paper-only research tooling. No strategy promotion, no live orders, no baseline PnL change.

## What was missing

Gate 4 of the crypto basis carry prereg needs a daily USDT/USDC collateral or
borrow yield series. Until now that input was either assumed at 0 percent or
pulled ad hoc, with no normalized artifact and no guard against silently
zero-filling the pre-2023 window. DeFiLlama has no borrow field, so the honest
keyless series is lending supply APY, explicitly labelled as a proxy.

## What changed

- `tools/fetch_defillama_collateral_yield.py` (stdlib `urllib.request`, keyless):
  - Discovers the largest-TVL Ethereum pool for each target from
    `https://yields.llama.fi/pools`: Aave v3 USDT/USDC and Compound v3 USDT/USDC.
    Verified IDs are kept as fallbacks if the pools index is unreachable.
  - Pulls `https://yields.llama.fi/chart/<pool_id>` with `timeout=30` and a
    polite exponential retry on HTTP 429/5xx (honors `Retry-After`; 404 and
    other 4xx are not retried).
  - Normalizes to daily records `date, pool_id, project, symbol, apy_pct, status`.
  - Every requested date before a pool first observation is
    `DATA_UNAVAILABLE` with `apy_pct: null`. Gaps after the first observation are
    also `DATA_UNAVAILABLE`. There is no forward-fill and no zero backfill.
  - `--write` saves to `audit_dashboard/data/defillama_collateral_yield.json`
    (the live JSON is generated, not committed).
  - `--offline-fixture <json>` reads pools/charts from a fixture and never
    touches the network, so the tests are deterministic.
  - Default window starts `2021-01-01`, matching Gate 4 of the prereg.
- `tests/test_fetch_defillama_collateral_yield.py`: 9 offline tests covering
  normal daily series parsing, pre-2023 dates marked `DATA_UNAVAILABLE` (no
  zero-fill), 429 retry, 5xx retry/exhaustion, no retry on 404, malformed rows,
  empty payloads, largest-TVL pool selection, and an end-to-end fixture write.

## Coverage (verified 2026-12-16, keyless)

- Aave v3 USDT (`f981a304-bb6c-45b8-b0c5-fd2f515ad23a`): first observation 2023-02-13.
- Aave v3 USDC (`aa70268e-4b52-42bf-a116-608b370f9501`): first observation 2023-02-06.
- Compound v3 USDC (`7da72d09-56ca-4ec5-a45f-59114353e487`): first observation 2022-10-06.
- Compound v3 USDT (`f4d5b566-e815-4ca2-bb07-7bcd8bc797f1`): first observation 2024-10-03.

The 2023-02-13 start for Aave v3 USDT means the Gate 4 window
2021-01-01..2023-02-12 remains `DATA_UNAVAILABLE`. It is not zero and not
carried backwards.

## How it feeds Gate 4

`docs/PREREG_crypto_basis_carry_v2_20261215.md` Gate 4 asks for daily
borrow/collateral yield for USDT/USDC over 2021-01-01 to present, with a
4 percent APY floor (+30 bps/mo) as the conservative proxy when data is missing,
flagged in results. This tool produces the DeFiLlama collateral-yield proxy
series and its coverage map, so the pre-2023 part can be flagged and filled
only with the prereg fallback, never with fabricated zeros. Per
`docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md`, the baseline
stays 0 percent and the DeFiLlama series is a labelled sensitivity
(`proxy_onchain_supply_apy`), not baseline carry PnL.

## Verification

- `set PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 && python -m pytest tests/test_fetch_defillama_collateral_yield.py -q`
  -> **9 passed**. The bare pytest command hits an unrelated global
  seleniumbase/pytest-playwright `--browser` plugin conflict in this
  environment; the same conflict breaks existing tests on main.
- Live dry-run (`python tools/fetch_defillama_collateral_yield.py --start-date 2023-02-01`):
  5,660 daily records, 5,027 OK, 633 `DATA_UNAVAILABLE`, no zero-fill.

## Limit

DeFiLlama supply APY is not a signed borrow rate and not venue margin
collateral yield. It starts in 2022-2023, not 2021-01-01. Gate 1-3
(1m spot/perp/mark alignment and 8h funding history) are out of scope here.

Paper only. No strategy was promoted and no carry claim follows from this tool.

## Review fix (MausBot-EltonsDesktop, 2026-12-16)

- **What was wrong:** `build_output` hardcoded `coverage_note` to say DeFiLlama
  pool history "starts 2023-02-13 for the verified stablecoin pools", which
  contradicted the per-pool start dates above for 3 of the 4 pools (Compound v3
  USDC starts 2022-10-06; Aave v3 USDC starts 2023-02-06; Compound v3 USDT
  starts 2024-10-03).
- **What changed:** `coverage_note` is now derived from each pool's actual
  `first_observation` (or `DATA_UNAVAILABLE` when a pool has no observations).
- **How verified:** added `test_coverage_note_reports_each_pool_first_observation`
  plus fixture assertions in `test_offline_fixture_write_never_hits_network`;
  ran `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest tests/test_fetch_defillama_collateral_yield.py -q`.
