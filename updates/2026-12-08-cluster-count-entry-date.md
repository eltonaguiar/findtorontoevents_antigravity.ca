# n_clusters=1 on 24 rows spanning up to 361 dates — the cluster key list had no `entry_date`

**Date:** 2026-12-08 · **Card:** t_dd6473f4 · **Generator:** `tools/strategy_hub.py`

## What was broken

`clustered_stats()` bucketed every trade by reading a hand-written key list:

    ("entry_ts", "signal_ts", "exit_ts", "entry_utc", "exit_utc")

A ledger stamped `entry_date` (26 hub rows, 3,284 trades) matched none of them.
Every trade fell into the single empty-string bucket, so the function returned
`n_clusters = 1` with `t_clustered = None` even though the ledger held hundreds
of distinct dates. `reclassify_from_trades()` then published `t = None` on
purpose for a one-cluster row ("a t across one bet is arithmetic, not
evidence"), `t_source` read `undefined (single entry-date cluster)`, and the
ladder's date cap pushed the row to OBSERVE:

    24 rows · 3,145 trades (3.0 % of the board) · 0 significance statistic
    worst: FX_CARRY_LONG_HIGH_YIELD 414 trades over 207 dates -> n_clusters 1
           HERMES-CRYPTO-ALT-CROSS-MOM 361 trades over 361 dates -> n_clusters 1

The same list also ordered `exit_ts` *before* `entry_utc`, so a UTC-stamped
ledger clustered on its exit date. And a ledger with no date at all reported
"undefined (single entry-date cluster)" — a different lie.

## What changed

1. **One declared key family, entry dates first** (`_HUB_ENTRY_DAY_KEYS` /
   `_HUB_EXIT_DAY_KEYS` → `_HUB_DAY_KEYS`): `entry_ts, signal_ts, entry_utc,
   entry_date, exit_ts, exit_utc, exit_date`. Entry families always win; exit
   families are the fallback. A trade with no date in any family gets its own
   undated bucket instead of being folded in with dated trades.
2. **An independent witness** (`_LEDGER_DATE_WITNESS`) of every date field a hub
   trade can carry. Written out again on purpose: a witness derived from the
   clustering list could never have caught a key missing from that list. Every
   trade's witness day must equal the day clustering used, or `ClusterKeyMismatch`
   fails loudly naming the row, the trade index and the field.
3. **`n_clusters <= distinct_entry_dates`, enforced per row**
   (`assert_cluster_invariant`): more clusters than dates, or one cluster over
   several dates, raises `ClusterInvariantError` naming the row id. Enforced on
   both minting paths — `reclassify_from_trades()` and
   `recompute_status_from_ledger()`.
4. **`cluster_t_block()`** — the t statistics for one ledger minted in ONE place
   (t_iid, clustered t, overlap-adjusted t, t_source, n_clusters, design_effect),
   so the generator and the repair tool cannot drift apart.
5. **`t_iid` withheld below 30 trades** (`T_IID_MIN_N`). T-ETF-01 published
   `t_iid = -17.89` on 2 trades; 31 rows lose their trade-level t this way and
   now carry `t_iid_suppressed` explaining it.

## Verification

* `python3 -m pytest tests/test_cluster_count_invariant.py -q` → **14 passed**
  (3 points / 3 dates ⇒ `n_clusters == 3`; entry_date and entry_ts ledgers
  cluster identically; the shipped bug, re-introduced by removing `entry_date`
  from the key list, raises `ClusterKeyMismatch` naming the row and the field;
  `t_iid` withheld at n=29, published at n=30; the remint gate fails a defective
  hub and passes the repaired one).
* Related suites unchanged: `test_hub_ledger_export`, `test_hub_pick_audit`,
  `test_hub_flaw_audit_invariants`, `test_strategy_frontier_gate` → all green.
* `python3 tools/remint_hub_clusters.py --check` on the hub **before** the fix:
  `24 violation(s) over 233 row(s) with a ledger`, each naming its row.
  **After:** `0 violation(s)`.
* `python3 tools/remint_hub_clusters.py --apply` re-minted 233 rows from their
  own `evidence.trades`; 24 gained a clustered t, 31 lost a sub-30-trade `t_iid`,
  0 invariant violations. Statuses were not touched — see below.

## Deliberately NOT done in this commit

* **No re-rank.** The 24 rows keep the status they were published with. The
  report `docs/strategy_hub/cluster_count_recompute.json` lists what a
  t-dependent re-rank would say, and three rows are flagged for review:
  `BOND_FOMC_RATE_DIRECTION_DRIFT` (OBSERVE → its t clause now fires,
  t 1.25 < 1.50), `OPTIONS_VXX_CONTANGO_TREND` and
  `BOND_AGGREGATE_CREDIT_MOMENTUM` (kill switch was NOT TESTABLE, now reads and
  passes). Those rows carry `evidence.falsifier_state_stale` so the untouched
  falsifier state cannot be read as agreeing with the new t.
* **No page/HTML rebuild.** `python3 tools/strategy_hub.py` on this host is not
  a faithful regen (the gitignored `pbo_cscv.json` is absent, which caps every
  CANDIDATE at OBSERVE and rewrites ~160 benchmark blocks). The regenerated
  `strategies.html` is produced by the next faithful regen — the exploration
  cron runs the fixed generator from `main` — and `render()` is what reads these
  numbers, so nothing needs hand-editing.

## Tooling added

* `tools/remint_hub_clusters.py` — re-mints the cluster statistics on published
  rows with the generator's own `cluster_t_block()`; `--check` is the gate
  (exit 1 with the row named), `--apply` writes the hub, `--report`/`--table`
  emit the before/after evidence. It refuses to touch any evidence key outside
  the published cluster/t set.

## Found while fixing: the flat export had the same missing-family bug

`_trade_row()` (which writes `trade_log.csv` and `all_trades.*`) read only
`entry_ts / signal_ts / exit_ts`, so the flat log carried a **blank `entry_utc`
and `stamp_kind = unknown` for all 26 date-stamped ledgers (3,284 trades)** even
though the hub held their dates. That is why `tools/hub_ledger_export.py`
reported 79 DRIFT rows and 30 "ledger lost its dates" rows against a hub whose
clusters were correct.

`_trade_row()` now stamps from the same key families (`_entry_stamp` /
`_exit_stamp`). Measured by regenerating the flat export from the reminted hub
and re-running `python3 tools/hub_ledger_export.py --check`:

| | before | after |
|---|---|---|
| MATCH | 152 | **200** |
| DRIFT | 79 | **33** |
| SUBSET | 2 | **0** |
| DRIFT rows "ledger has no dates" | 30 | **0** |
| rows whose t_source label contradicts the basis that reproduced it | 20 | **0** |
| `stamp_unknown` ledger rows | 30 | **0** |

The regenerated CSVs are **not** in this commit: the same regeneration also drops
455 trade rows for `BD-02/04/08/10`, four rows the hub currently publishes as
`BLOCKED_ON_DATA` with n=0 while the committed flat log still carries their
trades. Aligning that export to the hub is a separate finding (flat-export
drift), not a cluster-count change. The next faithful regen writes both.
