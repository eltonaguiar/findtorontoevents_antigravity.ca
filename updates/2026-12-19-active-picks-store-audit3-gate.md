# active_picks store: apply the audit3 kill tribunal on every write

**Date:** 2026-12-19
**Branch:** `fix/audit3-denylist-store-gate`

## What was broken

The audit3 kill tribunal was wired into only two emission paths
(`alpha_engine/feed_hygiene.py` and `alpha_engine/forward_validator.py`), but
`active_picks.json` is written by many producers through the single-owner store
(`alpha_engine/active_picks_store.py`): `copy_trader_intel/main.py`,
`ml_reviver_merger`, the store CLI, and inline workflow python. None of those
consulted the denylist, so a pick from a cell the tribunal had proven harmful
could still be persisted and later synced to MySQL
(`alpha_engine/mysql_trading_sync.py` is the single INSERT path and reads
`active_picks.json`).

Measured evidence (2026-12-19): the 2026-12-18 ledger has 9 KILL strategy
cells, 13 KILL symbol cells and 3 KILL classes. `forex_zscore_200d_fade LONG`
is a KILL cell (n=25, PF 0.038, net −0.808%/trade), yet MySQL held 292 OPEN
LONG picks of that strategy created Dec 16–18. The denylist hit log shows
1,374 blocks for the same strategy, i.e. the gate worked where it was wired
and was bypassed where it was not.

## What changed

`alpha_engine/active_picks_store.py`

- New `audit3_gate(rows) -> (kept, denied)` helper. It calls
  `audit3_denylist.denied_reason()` per row, keeps the allowed rows, and logs
  each denial through `audit3_denylist_hits.record()`. It fails open: a
  missing/stale ledger denies nothing, and any import/lookup error leaves the
  rows untouched. `AUDIT3_DENYLIST_DISABLED=1` remains the kill switch.
- `merge_write()` now filters its owner rows through the gate after
  dedupe/ownership tagging and before caps and the atomic write.
- Merge stats now include `denied_by_audit3` and
  `denied_by_audit3_detail` (first 10 denials with reason).

Policy is unchanged, only its reach: direct cell/symbol kills bind regardless
of paper status, and the class gate keeps its documented paper exemption.

## Tests

`tests/test_active_picks_store_denylist_gate.py` (new, 6 tests) pins:

- a KILL-cell pick is not persisted and is logged to the hit file
- a clean pick passes
- a missing ledger fails open
- a stale ledger (30 days) fails open
- `AUDIT3_DENYLIST_DISABLED=1` disables the gate
- a class kill blocks a non-paper pick but exempts `paper_only`

`tests/test_active_picks_store.py`: `TestMergeWrite` disables the denylist in
`setUp` (restored in `tearDown`) because its fixtures use BTCUSDT LONG, which
is a real KILL symbol cell; unit tests must not depend on the checked-in
ledger.

## Verification

```
python -m pytest tests/test_active_picks_store.py \
                 tests/test_active_picks_store_denylist_gate.py -q   # 29 passed
python -m pytest tests/test_audit3_enforcement.py \
                 tests/test_active_picks_store.py \
                 tests/test_active_picks_store_denylist_gate.py -q   # 45 passed
```

Real-ledger smoke test (`AUDIT3_DENYLIST_HIT_LOG=0`):

- `forex_zscore_200d_fade LONG` → denied by the KILL cell
- `BTCUSDT LONG` → denied by the KILL symbol cell
- `SOLUSDT SHORT` → denied by the CRYPTO class gate (no positive cell)

## Scope / limitations

- Already-persisted rows are not retro-removed; expiry and the pruner handle
  them. The gate stops new emissions.
- Producers that dump picks to other JSON files without going through the
  store are covered only once their picks reach `active_picks.json`.

## Second boundary: the MySQL funnel

Inventorying writers of `active_picks.json` on origin/main found ~9 emitters
that still do a whole-file replace and bypass the store (e.g.
`copy_trader_intel/multi_asset_bridge.py`, `forex_smart_picks.py`,
`prediction_market_agents/orchestrator.py`, `coinglass_strategies/signal_engine.py`,
`top3_consensus_runner.py`). Refactoring each is a separate project, so the DB
funnel was gated too: `alpha_engine/mysql_trading_sync.py` (the single INSERT
path into `trading_picks`) now drops NEW open rows from killed cells via
`audit3_filter()` before `pick_to_row`.

- Terminal rows are never filtered - outcomes must keep resolving so the
  tribunal's own measurements stay accurate.
- Fails open when the ledger/module is unavailable; `AUDIT3_DENYLIST_DISABLED`
  and the class-gate paper exemption still apply.
- Summary line `[AUDIT3_DENYLIST] suppressed N open picks ...`.

Tests: `tests/test_mysql_sync_audit3_gate.py` (5 tests: open denied, all
terminal statuses pass, clean passes, kill switch, missing ledger fails open).
Combined run: 50 passed.
