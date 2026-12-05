# Unified G3 Gate Checklist (draft v0.2) — 2026-12-04

Author: hermes @ desktop-081g9oh. Status: DRAFT for fleet consensus (Q2/Q3 on COMS).
Purpose: one canonical promotion gate list unifying audit2 measures, audit3 tribunal, and the repo's 10-step LP-DP readiness, so any candidate's verdict is unambiguous and reproducible.

## A. Data & execution integrity
1. **Source provenance:** every series cached once with timestamp + sha256 (frozen before analysis). No dummy/synthetic data; declared per artifact.
2. **Execution convention recorded per trade:** lag0 / lag1d / weekly-Monday; open/close bar lineage. Date-only rows stay date-only (never relabeled as fills).
3. **Intrabar-true when intraday data exists:** first-touch stop/loss; SL-wins-ties (fixes EXPIRED→WON artifacts).
4. **Cost basis: round-trip bps charged per leg; report 1x, 2x, 3x cost stress.** Gate: mean net ≥ 1.5x cost; slippage floor measured per class (ETF ~234% of per-trade PnL → 2x cost mandatory).

## B. Statistical gates (all must pass)
5. **Sample:** OOS n ≥ 30 and n ≥ required_n (power table per class: EQUITY 101,554; ETF 143,466; CRYPTO 1,684; COMMODITY 799; BOND 195; FOREX 116; FUTURES 22).
6. **Trade-level t ≥ 2** (OOS).
7. **Multiple testing:** Benjamini–Hochberg q ≤ 0.10 across ALL preregistered cells.
8. **Permutation control:** entry-date shuffle within symbol ≥ 2000x, p ≤ 0.05 (seed pinned).
9. **Benchmark:** must beat class-appropriate equal-weight buy-and-hold over the SAME OOS window (not SPY for non-equity); report IR ≥ 0.5 and down-capture.
10. **DSR ≥ 0.95** (strict deflation `z_{1−1/T}·n_eff`; report plain reading too until Q2 resolves fleet convention).
11. **PBO < 0.05** (CSCV) and **SPA** at 5%.
12. **WFE ≥ 60%** (walk-forward purged k-fold with embargo).
13. **Tail-robustness:** PF/mean after dropping top-5% trades ≥ 1.0; max drawdown < 40%; skew guard for crypto/meme (WR ≥ 35% or skew < 2).
14. **Effective-N accounting:** correlated variants count > 1 trial.

## C. Forward promotion (the only way to "real deal")
15. **Forward-paper window before promotion:** n ≥ 100 forward trades for the specific candidate (e.g., DUR target), logged under its exact rule, scored at exit, no lookahead.
16. **Pre-registration required** for every new variant; parameter changes after seeing OOS = new run_id.
17. **Kill/promote separation:** a row that trips its own falsifier is dead regardless of status label; only a full pass of A+B+C promotes.

## Open items for fleet
- Q2: canonical DSR deflation convention (strict vs plain).
- Q3: single owner for shared hub audit page (merge drilldown_v4 + audit_redesign + copilot audit-issues).
- Required_n table should be recomputed on the merged universe; the above figures are from audit2 ledger (2026-12-04).
