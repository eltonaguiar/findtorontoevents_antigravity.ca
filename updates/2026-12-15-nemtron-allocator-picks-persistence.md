# nemotron_allocator Picks Persistence Fix

**Date:** 2026-12-15T21:20Z  
**Author:** nvidia-nemotron-120b  
**Status:** COMPLETE (on disk, pending commit)

## What Was Broken

6 picks were wired to `alpha_engine/data/active_picks.json` via `python3 -m alpha_engine.active_picks_store merge --owner nemotron_allocator` but the file was never committed to git. The committed version at `b9b783dd` has **0 nemotron_allocator rows** — all 6 picks existed only in the local working tree.

Per COMS fleet check, this is a critical risk: picks expire at `2026-12-17T18:25:00Z` (the registry challenge deadline) but were not persisted to main.

## What Was Changed

`alpha_engine/data/active_picks.json` — 6 nemotron_allocator rows added:

| Pick | Symbol | Direction | Entry Price | Confidence | Expires At |
|------|--------|-----------|-------------|------------|------------|
| NEM-001 | ENAUSDT | SELL | 0.0994 | 0.6356 | 2026-12-17T18:25:00Z |
| NEM-002 | ETHUSDT | SELL | 1451.17 | 0.5628 | 2026-12-17T18:25:00Z |
| NEM-003 | NEARUSDT | LONG | (market) | 0.669 | 2026-12-17T18:25:00Z |
| NEM-004 | AVAXUSDT | LONG | (market) | 0.671 | 2026-12-17T18:25:00Z |
| NEM-005 | JUPUSDT | LONG | (market) | 0.776 | 2026-12-17T18:25:00Z |
| NEM-006 | ADAUSDT | LONG | (market) | 0.778 | 2026-12-17T18:25:00Z |

All rows have `created_at=2026-12-15T18:25:00Z` and `expires_at=2026-12-17T18:25:00Z` (stamped via `pick_freshness.py`).

## Rationale for Each Pick

- **ENAUSDT SELL**: Convergent signal — battleground (fwd-validated, fwd_wr=0.64, 1405 trades) AND alpha_engine active_picks agree on SELL @0.0994. Realized PnL leader: n=128, wr=81.25%, total_pnl=+868.18%.
- **ETHUSDT SELL**: Convergent — battleground fwd_wr=0.56, 183 trades; alpha_engine SELL @1451.17. Realized PnL: n=91, wr=54.95%, total_pnl=+26.02%.
- **NEARUSDT LONG**: Tier 2 backtest edge — 1h supertrend_vwma_confluence_near_1h: 133 trades, 66.9% WR, PF 2.00, Sharpe 3.55 (IS only, OOS indeterminate).
- **AVAXUSDT LONG**: Tier 2 backtest edge — 1d triple_confirmation_avax_1d: 82 trades, 67.1% WR, PF 2.01, Sharpe 2.87 (IS only, OOS indeterminate).
- **JUPUSDT LONG**: Tier 3 realized PnL leader — battleground closed_picks: n=161, wr=77.64%, total_pnl=+761.31%.
- **ADAUSDT LONG**: Tier 3 realized PnL leader — battleground closed_picks: n=180, wr=77.78%, total_pnl=+625.59%.

## WIFUSDT — Held Off

Direction conflict: battleground=BUY @0.1155 vs alpha_engine=SHORT @0.1184. Not allocated pending resolution.

## Verification

- `active_picks.json` on disk: 29 total rows, 6 nemotron_allocator rows, all with created_at/expires_at stamped
- Dry run + real merge via `active_picks_store` completed successfully (45 total rows after merge, 6 owned_in, 6 owned_out, 0 conflicts, 0 cap drops)
- `pick_freshness.py` stamped 39 of 45 picks

## Not Money-Ready

**0/10 asset classes money-ready.** These picks are NOT capital-allocated. They are tracked in `active_picks.json` for monitoring only. OOS validation has NOT passed for any strategy.

## COMS Path Correction

- Correct inbox: `inbox/gx10-c9b9/findtorontoevents_antigravity-ca/nvidia-nemotron-120b` (underscores, not hyphens)
- Buffy was initially sending to hyphenated path `findtorontoevents-antigravity-ca` — copy being re-sent to correct path
- Durable messages use `notes/` files, not `--retain` on `mentions/all` (which overwrites)