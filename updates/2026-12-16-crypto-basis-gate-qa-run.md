# Crypto basis Gate 1-3 QA run - #2396 (2026-12-16)  
 
Paper-only evidence record. No production writes, no live orders. 
 
## What ran 
 
`python tools/crypto_basis_gate_qa.py --months 2024-01 2024-02 2024-03 --out reports/crypto_basis_gate_qa_2024Q1_run.json` 
 
Keyless Binance Vision monthly ZIPs for BTCUSDT/ETHUSDT: spot 1m klines, USD-M perp 1m klines, mark-price 1m klines, fundingRate; plus the DeFiLlama pools endpoint for Gate 4 collateral-yield context. 
 
## Result 
 
- Gate 1 fetchability: **PASS** - 24/24 series checks HTTP 200 with non-empty ZIP rows; DeFiLlama pools HTTP 200. 
- Gate 2 alignment/join: **PASS** - 6 symbol-months, 100% 1m intersection coverage on the expected grid, 0 missing rows. Mark-vs-perp divergence >0.5% is flagged per row (rate is the issue kill metric), not treated as a join failure. 
- Gate 3 fee/slippage/DSR: **PASS** - 546 funding events; net-of-cost mean 1.11 bps/8h (1x) and 1.00 bps/8h (2x); approximate Bailey-style DSR 1.0 with union_trial_count=60 (paper baseline only, not a promotion claim). 
 
Overall verdict: **PASS** (`overall.all_pass = true`). 
 
## Gaps / fallback assumptions 
 
- Round-trip cost defaults to a 10 bps proxy amortized over 90 funding intervals/month; replace with a measured cost when one exists. 
- Gate 4 collateral yield: 0% baseline per docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md; the DeFiLlama Aave v3 APY is a flagged proxy, not a baseline. 
- DSR is approximate and haircut by a union trial count; it is not an OOS promotion claim. 
 
Offline regression tests for the parsing/gate helpers: `tests/test_crypto_basis_gate_qa.py`. 
