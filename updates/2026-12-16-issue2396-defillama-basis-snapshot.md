# Issue #2396 Gate 4 helper: DeFiLlama yield history + live basis snapshot (2026-12-16)

## What was open
Issue #2396 needs daily USDT/USDC earn rates for Gate 4 and a live basis
feed. No repo tool pulled DeFiLlama APY history or a keyless snapshot.

## What changed
- New tool `tools/defillama_basis_snapshot.py` (read-only, keyless).
  - `https://yields.llama.fi/pools` (15,183 pools, no borrow field).
  - `https://yields.llama.fi/chart/<pool_id>` daily APY rows (about 1,400
    rows per pool since 2023-02).
  - Live basis from Binance fapi premiumIndex mark price vs spot ticker,
    Bybit linear tickers, OKX BTC-USDT-SWAP.
  - A venue or pool error is recorded in `errors` and does not stop the rest.
  - Basis rows with `|basis_bp| > 500` are dropped (stale or delisted perp
    symbols).
- New offline tests `tests/test_defillama_basis_snapshot.py` (6 tests).

## Verification
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_defillama_basis_snapshot.py -q -o addopts="" -p no:cacheprovider` -> see run below.
- `python tools/defillama_basis_snapshot.py --dry-run` -> exit 0,
  `defillama_pools=4 errors=0 live_venues=3 live_errors=0`.
  Aave v3 Ethereum pools: WBTC 1,410 rows, USDT 1,403, WETH 1,407, USDC 1,410;
  first 2023-02-06/13, last 2026-12-16.
  Live basis at 2026-12-16 15:52 UTC: Binance BTC -4.36 bp, ETH -3.64 bp,
  SOL -5.58 bp; Bybit BTC -5.62 bp, ETH -6.53 bp, SOL -5.58 bp; OKX BTC -5.66 bp.

## Limit
The DeFiLlama series is a supply / collateral APY, not a signed borrow rate.
It starts 2023-02, not 2021-01. Gate 1/2 (1m spot+perp+mark QA) and Gate 3
(8h funding history 2021-01-01 to present) are not covered by this tool.
