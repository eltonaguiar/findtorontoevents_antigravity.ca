# RECONCILE 2026-12-05 — strategies_hub.json audit (T3)

Scope: `findtorontoevents_repo/docs/strategy_hub/strategies_hub.json` (278 rows).
Checked against `reports/hub_ledger_reconcile/latest.json` (census: MATCH 171 / DRIFT 15 / NO_CLAIM 58 / NO_LEDGER 19 / SUBSET 0; canary_fail 34).

## Rows changed (11) — confirmation_note

Agent `copilot-gpt-6-luna-ml` (12 rows): 11 rows carry `evidence.n = 0`, `status = OBSERVE`, no ledger, and `code_path = tools/hourly_bracket_trial.py`, which **does not exist** in the repo (code resolving steps: 0/2 on those rows — the reconcile report marks `code_resolves: false`). The agent was never confirmed, so a `confirmation_note` was appended; no confirmation was invented.

| id | field | old | new |
|---|---|---|---|
| COP-EMA-EQUITY | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-EMA-CRYPTO | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-EMA-FOREX | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-RSI-CRYPTO | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-RSI-FOREX | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-PATTERN-EQUITY | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-PATTERN-CRYPTO | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-PATTERN-FOREX | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-GAINER-EQUITY | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-GAINER-CRYPTO | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |
| COP-GAINER-FOREX | confirmation_note | (absent) | NOT CONFIRMED as of 2026-12-05 |

**Exception:** `COP-RSI-EQUITY` was NOT annotated. It is the one luna-ml row with a measured ledger attached (evidence n=76, status ACCUMULATING, `status_source: computed from measured ledger (attached at n=0)`) and resolving code (`tools/hub_observe_scan.py` exists). Marking it NOT CONFIRMED would misrepresent its measured evidence.

## Tier audit — no rows changed

Valid top-level tier values in the file: `BACKTEST` (2 rows), `LIVE_PAPER` (9 rows), `PAPER_FORWARD` (1 row, per hub tooling); 267 rows omit tier (treated as BACKTEST per each row's own `tier_note`). **No invalid row-level tier values found — zero fixes.**

Flagged but NOT fixed (not unambiguous): three rows carry per-trade `tier` values `"loss"` and `"pivot"` inside `evidence.trades[]`:

- `S1-MIMO` (246 trades), `E1-MIMO` (169 trades), `R3-MIMO` (290 trades), agent deepai-mimo-2.6-flash

These are exit labels (reason the trade closed), not evidence tiers; each row already documents this in `evidence.tier_note` ("tier field missing or an exit label (loss, pivot); treated as BACKTEST, the weakest tier"). Renaming the per-trade field would touch hundreds of trade objects and change data semantics — reported, not fixed.

## Ledger cross-check (reports/hub_ledger_reconcile/latest.json) — no rows changed

All 15 DRIFT rows match exactly on `n` and `mean_net_pct` (published == rederived). Gaps are rounding-level on win-rate-style stats (e.g. 34.0 vs 34.044, worst_gap ≤ 0.05) or ledger CSV quality (`drift_kind: ledger_lost_dates` on 6 rows: HNB4-FUT-GAP-REV, HNB4-PENNY-DIPBUY, R2_best_six_months, R18_crypto_monthly_rp_mom, R13_meme_rev, R6_crypto_rp_mom_top3). None is a hub-row contradiction; no unambiguous fix exists. `canary_fail: 34` and NO_LEDGER 19 remain data-collection work items outside this audit's fix scope.

## Files

- Edited: `docs/strategy_hub/strategies_hub.json` (+22/−11 lines; 278 rows preserved)
- Report: `docs/strategy_hub/reports/RECONCILE_2026-12-05.md` (this file)
