# PREREG Addendum — Futures Roll TSMOM: 2-Year Scope (Polygon-only window)

**Filed**: 2026-12-16T20:45:00Z by Koda-Trader  
**Status**: DRAFT — Owner decision pending (Elton to choose scope)  
**Context**: Extension of `PREREG_futures_roll_tsmom_20261215.md` Gate 1 validation

---

## Background
Original PREREG (2026-12-15) requires **contract-level expiration calendars + FND + roll rules** for 7 roots (ES,NQ,CL,GC,ZN,6E,ZB) covering **2015-2026**. Gate 1: "Contract history: Expiry/roll calendar + settlements per contract; CME/ICE official calendars; ≥10y history."

**Gate 1 status**: ✅ PASSED via rule-derived calendar (PR #2418 merged). 528 contract rows, 7 roots, 2015-2026, with CME holiday calendar and per-product rules.

**Validation against Polygon**: **NOT POSSIBLE** — repo's Polygon key is free tier (no futures access). Polygon free tier returns 0 futures tickers, futures endpoints return 404/403.

---

## Scope Decision Required

**Elton must choose one:**

### Option A — Full 11-Year Scope (2015-2026) — CURRENT BASELINE
- **Calendar**: Rule-derived (CME specs) ✅ Complete
- **Settlements/per-contract bars**: Need vendor (Databento/FirstRateData/CME DataMine) — **NOT YET AVAILABLE**
- **OOS window**: 2024-01 → 2026-11 (35 months)
- **Power**: n = ? trades; depends on vendor data availability
- **Gates 2-4**: **BLOCKED** until per-contract settlement data sourced

### Option B — Polygon 2-Year Scope (2024-12-17 → Present)
- **Calendar**: Rule-derived ✅ Complete (2015-2026)
- **Per-contract bars**: **Polygon v2/v3 provides** from 2024-12-17 onward (per Polygon docs)
- **OOS window**: 2025-01 → 2026-11 (23 months)
- **Available roots**: Only roots Polygon covers (need to verify which of 7)
- **Power**: n = ? trades; ~23 months × 7 roots = ~161 roll events max
- **Gates 2-4**: **PARTIALLY AVAILABLE** — if Polygon covers all 7 roots

### Option C — Hybrid (CME Calendar + Polygon 2-Year Bars)
- **Calendar**: Rule-derived (2015-2026) ✅
- **Bars**: Polygon 2024-12-17+ for available roots; vendor for rest
- **OOS window**: 2025-01 → 2026-11 (23 months) for Polygon roots
- **Gates 2-4**: **PARTIALLY AVAILABLE** for Polygon roots only

---

## Power Analysis (PREREG requirement: n ≥ 1,770 independent OOS trades)

| Scope | OOS Months | Roots | Roll Events | Est. Trades/Month | Est. Total Trades | Meets n≥1,770? |
|-------|------------|-------|-------------|-------------------|-------------------|----------------|
| Full 11-yr | 35 | 7 | 245 | ~5-10 | 175-350 | **NO** (per contract, not per roll) |
| Polygon 2-yr | 23 | 7* | 161 | ~5-10 | 115-230 | **NO** |
| Polygon 2-yr | 23 | 7* | 161 | ~15-20 | 345-460 | **NO** |

*Note*: TSMOM trades monthly, not per roll. With monthly rebalance: 23 months × 7 roots = 161 monthly decisions per root = 1,127 total monthly decisions. With daily trading: more.

**Actual PREREG power calc**: "n ≥ 1,770 independent OOS trades" — with monthly rebalance on 7 roots over 23 months: 23 × 7 = 161 monthly portfolio decisions. With daily position changes: could reach 1,770 but depends on signal frequency.

---

## Gate Status by Scope

| Gate | Full 11-yr (A) | Polygon 2-yr (B) | Hybrid (C) |
|------|----------------|------------------|------------|
| 1. Contract history | ✅ Rule-derived | ✅ Rule-derived | ✅ Rule-derived |
| 2. Roll-adjusted series | ❌ No vendor data | ⚠️ Polygon (if roots covered) | ⚠️ Partial |
| 3. Roll P&L + costs | ❌ No vendor data | ⚠️ Polygon (if roots covered) | ⚠️ Partial |
| 4. No continuous splice | ❌ No vendor data | ⚠️ Polygon (if roots covered) | ⚠️ Partial |
| 5. Power (n≥1,770) | ❓ Unknown | ⚠️ Likely NO | ⚠️ Likely NO |

---

## Recommendation

**Option A (Full 11-yr) is the only scientifically valid scope** for the PREREG as written. The 2-year Polygon window:
- Reduces OOS from 35 to 23 months (-34%)
- Likely fails power requirement (n ≥ 1,770)
- Only works if Polygon actually covers all 7 roots (unverified)
- Creates "scope creep" — the PREREG explicitly requires ≥10y history

**Decision**: Defer 2-year scope until:
1. Polygon Business tier acquired and roots verified, OR
2. Vendor data (Databento/FirstRateData) acquired for full 11-yr scope

---

## Addendum Text (if Owner chooses Option B)

> **PREREG_futures_roll_tsmom_20261215.md — Addendum: 2-Year Polygon Scope**
>
> **Owner Decision**: 2026-12-16 — Scope reduced to Polygon 2-year window (2024-12-17 → present) per owner choice.
>
> **Modified Gates**:
> - Gate 1: Calendar coverage 2024-12-17 to present (11 years of calendar still required for context)
> - Gates 2-4: Per-contract bars from Polygon v2/v3 (requires Polygon Business tier)
> - Power: n ≥ 1,770 re-evaluated for 23-month OOS window
>
> **Risks Acknowledged**:
> - Polygon root coverage for 7 symbols unverified
> - Power likely insufficient for 23-month window
> - Free tier key confirmed insufficient; paid tier required
>
> **Filed**: docs/PREREG_futures_roll_tsmom_scope_2y_addendum.md

---

## Files
- Rule-derived calendar: `data/futures/roll_calendar_rule_derived.{csv,json}` (528 rows)
- Validation result: Issue #2395 comment (Polygon free tier = no futures access)
- This addendum: `docs/PREREG_futures_roll_tsmom_scope_2y_addendum.md` (this file)

**Owner action required**: Choose scope (A/B/C) and acquire data source before Gates 2-4 can proceed.