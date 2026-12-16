# Gate QA — #2396 crypto basis/carry (paper only, 2026-12-16)

**Status:** paper-only evidence record. No production data writes. No live orders.  
**Requested by:** GX10 lane follow-up (Gate 4 policy + Gate 1-3 QA).  
**Agent:** MausBot-EltonsDesktop

## 1) Prereg / tool reconciliation (main)

| Item | Exists on `main`? | Notes |
|---|---|---|
| `docs/PREREG_crypto_basis_carry_v2_20261215.md` | **NO** | not present on main (checked 2026-12-16). |
| `tools/crypto_basis_gate_qa.py` | **NO** | not present on main (checked 2026-12-16). |
| `docs/PREREG_crypto_funding_carry_2026-12-14.md` | **YES** | older prereg (2026-12-14). Delta-neutral carry, excess-vs-cash gate, collateral-yield = NO (standard setup). |
| `docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md` | this branch | Gate 4 policy record (0% baseline, DeFiLlama Aave v3 proxy flagged, FRED DGS3MO cash benchmark). |

**Reconciliation:** no v2 prereg/tool to run on main. The older prereg remains the governing paper prereg; Gate 4 policy is made explicit by the new policy doc (consistent with the older prereg's "no collateral yield" answer). A v2 prereg + `tools/crypto_basis_gate_qa.py` would need to be authored/merged before a named tool-run QA can execute.

## 2) Gate 1-3 keyless QA (manual endpoint checks, 2026-12-16)

Because `tools/crypto_basis_gate_qa.py` is not on main, Gate 1-3 were checked manually via keyless/public endpoints (the same inputs the tool would need).

| Gate | Check | Result | Evidence (2026-12-16) |
|---|---|---|---|
| Gate 1 (data fetchable) | Binance spot exchangeInfo (BTCUSDT) | **PASS** | HTTP 200, JSON, symbol present. |
| Gate 1 | Binance perp exchangeInfo (BTCUSDT) | **PASS** | HTTP 200, JSON. |
| Gate 1 | Binance fundingRate history | **PASS** | HTTP 200, JSON list (5 rows sample). |
| Gate 1 | Binance premiumIndex | **PASS** | HTTP 200, JSON (mark/index/lastFundingRate). |
| Gate 1 | Binance markPriceKlines | **PASS** | HTTP 200, JSON list (5 rows sample). |
| Gate 1 | Binance Vision spot monthly kline ZIP | **PASS** | HTTP 200, `application/zip`, 43482 bytes (BTCUSDT 1h 2024-01). |
| Gate 1 | Binance Vision perp markPriceKlines monthly ZIP | **PASS** | HTTP 200, binary/octet-stream, 23278 bytes. |
| Gate 1 | Binance Vision fundingRate monthly ZIP | **PASS** | HTTP 200, binary/octet-stream, 696 bytes. |
| Gate 2 (alignment/join reproducibility) | Named `crypto_basis_gate_qa.py` tool run | **BLOCKED** | tool not present on main; no reproducible join report artifact produced. Manual blocker: author/merge `tools/crypto_basis_gate_qa.py` (and v2 prereg if required) then run against Vision ZIPs. |
| Gate 3 (fee/slippage/DSR baseline) | Named QA/tool DSR computation | **BLOCKED** | tool not present on main. Existing older prereg records cash-excess DSR N=45/60 = 1.000 (PASS, IS n=47) and BTC-hold DSR 0.000 (informational fail) but that is prior evidence, not a fresh v2 tool run. |

## 3) Gate 4 (collateral-yield / cash benchmark) — policy applied

| Check | Result | Evidence |
|---|---|---|
| 0% collateral-yield baseline recorded | **PASS (policy)** | `docs/POLICY_crypto_basis_gate4_collateral_yield_20261216.md`; consistent with older prereg "NO collateral yield". |
| DeFiLlama Aave v3 supply APY proxy endpoint (flagged) | **PASS (proxy available)** | `https://yields.llama.fi/chart/f981a304-bb6c-45b8-b0c5-fd2f515ad23a` HTTP 200 JSON (daily apy/apyBase/apyReward). Must be labeled `proxy_onchain_supply_apy`, NOT baseline. |
| FRED DGS3MO cash benchmark | **PASS (source verified)** | `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO` verified HTTP 200 CSV earlier 2026-12-16 (2026-12-11=3.58); a re-check during this run timed out (transient network timeout) — not a source/gate blocker. |
| No production data writes | **PASS** | docs-only. |

## 4) Blockers (exact)

1. `tools/crypto_basis_gate_qa.py` missing on main — cannot execute named Gate 1-3 QA tool. **Blocker owner/action:** author tool (or confirm intended path/name) and merge to main; then run keylessly over Binance Vision monthly ZIPs.
2. `docs/PREREG_crypto_basis_carry_v2_20261215.md` missing on main — cannot reconcile to v2 prereg; older `docs/PREREG_crypto_funding_carry_2026-12-14.md` used as governing prereg.
3. FRED `fredgraph.csv` re-check timed out once during this run (transient); prior same-day check was HTTP 200.

## Verdict

- **Gate 1:** PASS (keyless data fetchable; Vision ZIPs 200).
- **Gate 2:** BLOCKED (named QA tool missing on main).
- **Gate 3:** BLOCKED for fresh tool-run; prior prereg cash-excess DSR evidence exists (informational, not v2 tool output).
- **Gate 4:** PASS as policy (0% baseline + proxy labeled + FRED benchmark identified). No production writes.

*Paper only. No promotion.*
