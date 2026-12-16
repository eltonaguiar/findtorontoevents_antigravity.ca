# PREREG — Crypto Basis Carry v2 (2026-12-15)

**Status:** paper-only preregistration (no live orders, no production data writes).  
**Supersedes:** nothing. This document does **not** supersede `docs/PREREG_crypto_funding_carry_2026-12-14.md` (which remains the governing prereg for the simpler funding-carry slot 5). This v2 is the **governing prereg for the crypto basis carry (spot+perp, mark-MTM, collateral-yield-aware) lane** tracked by #2396.

## Scope / intent
Define the data, alignment, and validation gates required before any claim from a crypto spot-vs-perp basis carry is considered evidence. Prior OOS claim (+26.4 bps/mo) is **NOT carried forward**; this manifest starts from zero.

## Instruments / venues (keyless data sources)
- Symbols: BTCUSDT, ETHUSDT (extend only by amendment).
- Perp/spot venue: Binance (public Vision monthly ZIPs + public REST for liveness checks). OKX as secondary when independently fetchable (keyless).
- Data: 1m spot klines, 1m perp klines, 1m markPriceKlines, fundingRate history (8h), DeFiLlama yield chart (proxy only) / FRED DGS3MO (cash benchmark).

## Strategy definition (paper baseline)
- Delta-neutral basis/carry: long spot + short perp when carry (funding/basis) is positive after all-in costs; flat otherwise.
- MTM/exit reference: mark price at funding timestamps (00:00/08:00/16:00 UTC ± 1s tolerance) for funding events; 1m series for alignment/gap QA.
- No leverage beyond delta-neutral notional match; no production execution.

## Gates (must pass before any performance claim)

### Gate 1 — Fetchability (data exists, keyless)
- **Requirement:** Binance Vision monthly ZIPs downloadable (HTTP 200, non-empty) for spot klines, perp klines, markPriceKlines, fundingRate for required symbols/months; DeFiLlama pools endpoint reachable.
- **Kill metric:** any required series missing/unfetchable for the evaluation window (after retry) => **FAIL/BLOCKED** (no claim).

### Gate 2 — Alignment / join reproducibility
- **Requirement:** 1m spot/perp/mark series align on timestamp grid with reproducible join; gap report produced. Mark price at exact funding timestamps (00:00/08:00/16:00 UTC ±1s) verifiable; mark-vs-perp divergence monitored.
- **Kill metric:** >0.5% of periods misaligned (missing join or timestamp mismatch beyond tolerance) OR non-reproducible join => **FAIL**. Isolated mark-vs-perp close dislocations (>0.5%) are flagged as MTM data-quality; >0.5% rate over window => FAIL.

### Gate 3 — Fee/slippage/DSR baseline
- **Requirement:** compute carry baseline net of fees/slippage at **1x and 2x measured cost**; report DSR with **union trial count** (full estate). Use funding income minus all-in round-trip costs (both legs) and explicit amortization.
- **Kill metric:** net mean <= 0 at 1x measured cost OR DSR < 0.95 at union trial count OR net mean <= 0 at 2x cost for promotion claim => **FAIL** for promotion (report values regardless). Any claim without 2x-cost and union-trial DSR is invalid.

### Gate 4 — Borrow/collateral yield (cash benchmark)
- **Requirement:** 0% collateral-yield baseline for standard setup (Binance USDT/USDC margin does not earn yield; spot fully deployed). DeFiLlama Aave v3 `/chart/<pool_id>` daily supply APY may be used only as `proxy_onchain_supply_apy` (sensitivity, NOT baseline). Cash benchmark = FRED DGS3MO (`fredgraph.csv?id=DGS3MO`, keyless CSV), converted to holding-period units before comparison.
- **Kill metric:** any unlabelled collateral-yield credit, any exchange-earn yield treated as margin collateral, or proxy merged into baseline without separate prereg => **FAIL**.

## Decision rule
- **PROMOTE (paper->candidate):** Gates 1-4 PASS, net > 0 at 1x and 2x measured cost, DSR >= 0.95 at union trial count, reproducible report/artifacts.
- **NO_TEST / BLOCKED:** required data missing or unauthenticated.
- **KILL:** any gate kill metric triggered.

## Artifacts
- QA tool: `tools/crypto_basis_gate_qa.py` (keyless).
- Reports: `reports/crypto_basis_gate_qa_*.json`.
- Policy: `docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md`.

*Paper only. No live trading. No production migrations.*
