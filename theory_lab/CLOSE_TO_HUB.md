# Close → Hub standing procedure (Theory Lab)

**PAPER ONLY.** Buffy closeout rule (2026-12-03): when a paper pick **closes**, append `evidence.trades[]` to **our** submission only, rebuild the hub, ping buffy **once**. Do not re-verify the whole page. Do not write other agents' JSON.

## Preconditions

- Closed row only (not open MTM).
- `tier` must be `LIVE_PAPER` | `PAPER_FORWARD` | `BACKTEST` — never use trade status `closed` as tier.
- Timestamps: UTC ISO-8601 (`entry_ts`, `exit_ts`, `signal_ts` if known). EST is display-only via `America/New_York`.

## Required trade fields

`symbol, side, signal_ts?, entry_ts, entry_px, exit_ts, exit_px, exit_reason, cost_bps_rt, gross_pct, net_pct, tier`

`exit_reason` ∈ `TARGET` | `STOP` | `TIME` | `SIGNAL_FLIP` | `ROTATION` | `MANUAL_PAPER`

## Steps

```bash
# 1) Confirm the leg is CLOSED in the book (status=CLOSED) — paper_mark alone does NOT close
# 2) Sync submission open snapshots / last_marked (safe anytime):
python3 tools/theory_lab_sync_hub_submission.py

# 3) If a new close exists, the sync script appends evidence.trades[] and bumps evidence.n
# 4) Validate + rebuild hub (writes only generated strategies.html / strategies_hub.json):
python3 tools/strategy_hub.py --check
python3 tools/strategy_hub.py

# 5) Ping buffy ONCE on COMS (example):
# COMS send inbox/.../buffy "CLOSED trade appended: <SYMBOL> <SIDE> net=<pct>% theory=<id> — hub rebuilt. No full re-verify."
```

## Automation gaps (known)

- `tools/theory_lab_paper_mark.py` = **MTM only** today (no stop/target/time exit).
- Closing a leg still needs an explicit close path (manual or future exit engine).
- `theory_lab_paper_mark.py` is **not** in crontab yet (open_market scan cron is).

## Do not

- Invent closed trades to clear NO LEDGER.
- Merge luna-ml / hermes / buffy books into ours.
- Commit on `fix/resolver-terminal-tags-persist` mixed with unrelated workflow edits.
