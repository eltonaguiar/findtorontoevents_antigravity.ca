# 2026-12-14 — Audit4 v2: all 10 classes, /audit-x coverage cross-check, mutual-fund lane

Edited `audit_dashboard/audit4.html` (single self-contained file, dark mode included).

## What changed
1. **All 10 classes** from `money_ready_verdict.json` now appear: CRYPTO, EQUITY, FUTURES, COMMODITY, FOREX, ETF,
   BOND, PENNY_STOCK, MEME, MUTUAL_FUND. New section 02 shows n / WR / PF / verdict for each, intrabar-truth,
   beside the /audit3 ledger's independent n / PF / verdict. "Cheap stocks" is not a separate class on any
   surface; PENNY_STOCK is the nearest one and is labelled as such.
2. **Coverage cross-check** (section 04): which of the 10 classes each surface carries — /audit readiness,
   /audit2 truth, /audit3 ledger, /audit2 forward pods, /audit4 challenger. Shows /audit3 has no bucket for
   MEME, PENNY_STOCK, MUTUAL_FUND (7/10), and that BOND/MEME/PENNY_STOCK/MUTUAL_FUND have never been challenged
   by us at all.
3. **Mutual funds comparison** (section 05): the only mutual-fund work is a hard-gate screener
   (`alpha_engine/data/mf_screening_results.json`, 8 funds: 2 pass FXAIX/SWTSX, 6 fail min-initial/expense/
   turnover); n=0 resolved picks, no NAV backtest and no ranking test, so it is a quality filter, not a
   predictor of best fund. What it would take to make it a prediction test is stated on the page.
4. Dark mode from PR #2294 is kept (prefers-color-scheme + persisted toggle).

## Sources (all fetched from origin/main, not typed)
`audit_dashboard/data/money_ready_verdict.json` (2026-12-14 13:13Z), `audit3_ledger.json` (2026-12-13 18:35Z),
`audit_surface_truth.json`, `alpha_engine/data/mf_screening_results.json` (2026-11-15), plus the round-1/round-2
challenger ledgers.

## Verification
Headless Chromium: 9 tables, 8 cards, 20 wide-table rows, no horizontal overflow, no JS errors; screenshots of
the state, coverage and mutual-fund sections inspected. `audit4-page.yml` guards still apply (markers, no raw
inf/NaN).
