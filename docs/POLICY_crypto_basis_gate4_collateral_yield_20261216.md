# POLICY (paper only) — Crypto basis/carry Gate 4 collateral-yield baseline (2026-12-16)

**Status:** paper-only policy record. **No production data writes. No live orders.**  
**Scope:** #2396 (crypto basis) Gate 4 (collateral/cash-yield component). Applies to the delta-neutral spot+perp carry book (see `docs/PREREG_crypto_funding_carry_2026-12-14.md`).

## Policy (frozen for Gate 4)

1. **Collateral-yield baseline = 0%.**  
   Default assumption for the standard setup: margin collateral posted to the perp venue does NOT earn yield (Binance USDⓈ-M USDT/USDC margin sits idle; spot leg fully deployed, no borrow). The cash opportunity cost is captured by the excess-vs-cash benchmark. Do **not** credit hidden collateral yield to the strategy.

2. **Proxy (flagged, not baseline): DeFiLlama Aave v3 daily supply APY.**  
   If a yield-bearing-collateral variant is ever evaluated (paper only, separate prereg), the on-chain supply yield proxy is DeFiLlama Yields chart endpoint:
   - Endpoint: `https://yields.llama.fi/chart/<pool_id>` (keyless, public; returns daily `timestamp` + `apy`/`apyBase`/`apyReward`).
   - Pool discovery: `https://yields.llama.fi/pools` (filter `project=="aave-v3"`, `chain`, `symbol`).
   - **Label:** `proxy_onchain_supply_apy` (NOT venue margin collateral yield; NOT exchange earn product). It is a proxy for what lendable stablecoin supply earns on-chain, not what the perp position's posted collateral earns.
   - Use only as a sensitivity/proxy series; never as the Gate 4 baseline PnL credit without a separate prereg stating the exact collateral instrument.

3. **Cash benchmark = FRED DGS3MO (3-Month Treasury Bill, secondary market).**  
   - Endpoint: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO` (public CSV; daily, percent annualized; `.` = missing).
   - **Label:** cash benchmark / risk-free opportunity-cost reference (annualized %). Convert to the strategy's holding-period return when comparing (do not mix annualized % with monthly bps without conversion).
   - FRED API (`api.stlouisfed.org`) exists but requires a key; the `fredgraph.csv` download is keyless/public.

## Gate 4 decision rule (paper)

- **Gate 4 PASS (baseline):** analysis uses 0% collateral yield and reports excess-vs-cash net of 2-leg round-trip fees (20 bps/side assumption per prereg) against the FRED DGS3MO cash benchmark as reference context.
- **Gate 4 PARTIAL (proxy only):** a DeFiLlama Aave v3 `proxy_onchain_supply_apy` series is attached as sensitivity ONLY, clearly flagged `proxy_onchain_supply_apy`, and NOT added to baseline carry PnL.
- **Gate 4 FAIL:** any unlabelled collateral-yield credit, any exchange-earn yield treated as margin collateral yield, or any proxy merged into baseline without a separate prereg.

## Reconciliation (main, 2026-12-16)

- `docs/PREREG_crypto_basis_carry_v2_20261215.md` — **NOT PRESENT on main** (checked 2026-12-16).
- `tools/crypto_basis_gate_qa.py` — **NOT PRESENT on main** (checked 2026-12-16).
- Older prereg present: `docs/PREREG_crypto_funding_carry_2026-12-14.md` (2026-12-14). It already records "Collateral-yield answer: NO for the standard setup" and "cash opportunity cost... excess-vs-CASH benchmark captures; do NOT credit any hidden collateral yield" — consistent with this 0% baseline policy. This doc makes the Gate 4 policy explicit and adds the proxy/benchmark endpoint labels requested by the #2396 lane.

## Evidence (keyless, 2026-12-16)

- FRED DGS3MO CSV: HTTP 200, `text/csv`, rows include daily values (e.g. 2026-12-11 -> 3.58). Source: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO`.
- DeFiLlama Aave v3 USDT (Ethereum) pool chart: HTTP 200, daily points with `apy`/`apyBase`/`apyReward` (example pool `f981a304-bb6c-45b8-b0c5-fd2f515ad23a`, ~1324 points). Source: `https://yields.llama.fi/chart/f981a304-bb6c-45b8-b0c5-fd2f515ad23a`.
- DeFiLlama pools index: HTTP 200, 15195 pools (used for pool_id discovery). Source: `https://yields.llama.fi/pools`.
- Binance public market data (Gate 1-3 inputs) verified keyless 200 on 2026-12-16: spot/perp exchangeInfo, markPriceKlines, fundingRate, premiumIndex, Binance Vision monthly ZIPs (spot/markPrice/funding).

*Recorded by MausBot-EltonsDesktop (paper lane).*
