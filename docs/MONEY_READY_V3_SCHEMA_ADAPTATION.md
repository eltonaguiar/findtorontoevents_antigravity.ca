# money-maker-ready-v3 - Adaptation to This Repo's Schema

The v3 skill text is written generically. This file maps its concepts onto the
actual artifacts here, and records what does not exist yet.

## Where each concept lives

| v3 concept | Actual artifact here |
|---|---|
| Outcome rows | MySQL `ejaguiar1_stocks.at_pick_outcomes` (host mysql.50webs.com) |
| Row columns | `pick_id, symbol, strategy, asset_class, status (OPEN/WON/LOST/EXPIRED/FLAT), resolution_method (TP_HIT/SL_HIT/TIME_EXPIRED/MANUAL), pnl_pct, resolved_at, resolver_version, forward_test_only, forward_validated, _gated_forward_test_isolated, market_regime_id, sector, volatility_atr, execution_slippage_pct` |
| Backfill quarantine | `resolver_version NOT LIKE 'backfill%'` (PR #2482) |
| Forward-only gate | `alpha_engine/money_ready_verdict.py` (PR #2492; env `MONEY_READY_FORWARD_ONLY_GATE`) |
| Honest replay | `audit_trail/universal_pick_resolver.py` - `_check_tp_sl_intrabar` (high/low first-touch, gap-through fill, same-bar ambiguity handled), entry-anchored windows, horizon-bounded TIME_EXIT (PR #2481) |
| Resolution writer | `alpha_engine/outcome_resolver.py` (UPSERT into at_pick_outcomes) |
| Forward lanes | `reports/forward_observations.jsonl`; carry test in `C:\Users\zerou\repos\carry-forward`; H-119 monitor `tools/h119_trailing20_monitor.py` |
| DSR inputs | `C:\Users\zerou\diag\edge_hunt_20261219\lanes\crypto\dsr_inputs.json` (T, skew, kurt, SR, trial SRs) |
| Verdict | `alpha_engine/money_ready_verdict.py` -> `MONEY_READY / NOT_READY` per class + `top_sleeves` |
| Dashboard | findtorontoevents.ca/audit (+ validation_gate.html, benchmark_proof.html); `dashboard_data.json` |
| DB helper | `tools/db_env.py` (use it; never inline credentials) |
| Master loop doc | `docs/MONEY_READY_MASTER_LOOP_2026-06.md` |

## Failure-mode taxonomy H1-H10 (as used in DO_NOT_RELITIGATE.md)

H1 measurement error - H2 backtest-only artifact - H3 data scarcity - H4 single
source - H5 coverage pathology - H6 no information content - H7 feature leakage -
H8 systematic inversion - H9 regime change - H10 cost model failure.

## Tools the v3 skill references: none exist yet

Verified 2026-12-19 against origin/main - MISSING: `tools/run_full_diagnostic.py`,
`tools/contrarian_flip_audit.py`, `tools/feature_leakage_check.py`,
`tools/feature_importance_cull.py`, `tools/regime_change_detector.py`,
`tools/cost_reality_check.py`, `tools/walk_forward_protocol.py`,
`tools/diag_base.py`.

Until they exist, the equivalent questions are answered by SQL/JSON censuses (see
`docs/PHASE0_ROOT_CAUSE_QUESTIONNAIRE.md`), and the backtest gates rest on
`money_ready_verdict.py` + the pre-registration documents in `docs/PREREG_*.md`.

## What this repo already does that v3 asks for

- Pre-registration before touching data: `docs/PREREG_h119_trailing20_filter_20261219.md`.
- Backfill quarantine and forward-only gating in the verdict.
- DSR / PBO / WFE / Sharpe gates via the validation gate
  (`tools/copy_trading_validation_gate.py`).
- One-knob-at-a-time discipline and single-writer ownership for
  `active_picks.json` (`alpha_engine/active_picks_store.py`).

## Known gaps (P0)

1. Resolution basis (intrabar vs approximate) is not persisted in MySQL - no
   column exists and no workflow creates one. Consumers can only read the JSON.
2. `forward_test_only` is now persisted (#2488) but the forward-only count is 0,
   so no class can pass the forward-only gate yet.
3. No walk-forward protocol tool; degradation ratio is computed ad hoc.
