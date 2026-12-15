# Preregistration Manifest — CRYPTO Basis/Funding/MTM Carry (H-243b)

**Status:** SEALED 2026-12-15, before any backtest/analysis.

**Baseline:**
- Prior perp funding carry (PR #94, H-243 v1) was pre-registered and tested — FAIL (see COMS/PR #94, merge c818ce0f).
- Slot 5 (crypto_funding_carry) is ALREADY REGISTERED (PR #2347) with FROZEN promote gates: "(a) forward excess-vs-cash mean > 0 AND 95% CI excludes 0 after >=12 monthly marks" (delta-neutral: excess vs CASH, not hold). This manifest aligns to that gate; no parallel gate is defined.

**What is NEW vs H-243 v1 / PR #2347:**
- Hysteresis 40bp/mo entry trigger
- Drift-band ±7.5% rebalance (no monthly reset)
- Returns measured on capital committed (margin+collateral), not notional
- T-bill/cash hurdle enforced
- Mark-price MTM (not trade-price)
- N_eff deflation for cross-asset corr ~0.53

**Hypothesis (H-243b):** Delta-neutral spot-long/perp-short carry on BTC/ETH + top-10 USDT perps; enter if 30d mean funding > 40bp/mo; exit if 7d funding < 0bp/mo or < -10bp/mo (hysteresis); rebalance if drift > ±7.5%.

**Data-first gates (FAIL-CLOSED):**
- Spot and perp prices must be stored SEPARATELY
- Mark-price MTM (not trade-price)
- Funding at actual settlement timestamps
- Must have entry/exit basis, borrow rates, margin/liquidation/collateral yield, venue fee tiers
- N_eff deflation for corr ~0.53
- Data audit (board #169) confirms: ONLY 5-symbol funding, NO spot/perp split, NO mark-price, NO borrow rates. => GATE FAILS; NO BACKTEST IS PERMITTED.

**Cost:** 20bp RT/leg 1x, 40bp 2x

**Returns:** On capital committed (margin+collateral), vs cash/T-bill hurdle

**Power:** n≥1,080 8h cycles at DSR 0.95 (106-trial registry)

**File:** PREREG_crypto_basis_carry_v2_20261215.md

No results, no backtest, NO DATA PASSES GATES. Manifest sealed.
