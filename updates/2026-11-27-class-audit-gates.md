# Per-class data-quality gates are now executable: `tools/asset_class_audit_checks.py`

**Date:** 2026-11-27 · **File:** `tools/asset_class_audit_checks.py` · **Status:** runs clean, 51 gates, 41 failing.

## Why

The seven class boards are full of measured SQL, but each number was a one-off ad-hoc query. Nobody could tell
whether a class had improved or regressed since. The boards also mixed **payload-slice** figures with **table-wide**
figures, which is how "CRYPTO duplicates 3.0 %" and "EQUITY 3 duplicate rows" got written down while the tables are
actually far worse.

This tool makes each defect a named gate with a threshold, so it is either PASS or FAIL on every run.

## Gates

Global (once per run):

| gate | threshold |
|---|---|
| `label_drift` | no `category` outside the canonical upper-case enum |
| `empty_category` | zero rows with an empty `category` |

Per class (`trading_picks`, `upper(category)=<CLASS>`):

| gate | threshold | why |
|---|---|---|
| `null_pnl_share` | ≤ 55 % | above that no rate is quotable |
| `null_closed_at_share` | ≤ 55 % | a row with no close cannot enter a time statistic |
| `duplicate_share` | ≤ 10 % | duplicates invalidate every win rate |
| `open_share` | ≤ 60 % | above that the resolver is behind |
| `bad_side_stops` | 0 | a stop on the wrong side is a guaranteed win/loss |
| `weekend_closes` | 0 | markets are shut |
| `unlabelled_zero_pnl` | 0 | `pnl=0` with a non-flat status is unresolved data wearing a number |

With `ejaguiar1_backtests` reachable (it is not, for the `ejaguiar1_stocks` user — see below):

| gate | threshold |
|---|---|
| `backtest_coverage` | ≥ 1 row for the class |
| `backtest_outcomes` | ≤ 50 % null `pnl_pct`, wins and losses both present |

Usage:

```bash
python3 tools/asset_class_audit_checks.py                       # all classes + backtest DB
python3 tools/asset_class_audit_checks.py --skip-backtests      # fast
python3 tools/asset_class_audit_checks.py --class ETF BOND --json out.json
```

Exit code is 1 when any gate fails, so it is CI-ready as-is. It is read-only.

## Baseline, 2026-11-27

```
10/51 gates passed, 41 failed
```

| class | null pnl | null closed | duplicates | open | bad stops | weekend | unlabelled zero |
|---|---|---|---|---|---|---|---|
| CRYPTO | 36.2 % | 48.4 % | **14.6 %** (6,398) | 48.4 % | **792** | **2,768** | 712 |
| EQUITY | 43.2 % | **74.0 %** | **71.0 %** (10,281) | **73.6 %** | **440** | 177 | 830 |
| FOREX | **64.7 %** | **72.4 %** | **63.2 %** (40,872) | **72.3 %** | 122 | **776** | 85 |
| ETF | 53.4 % | 61.8 % | **14.6 %** (153) | 61.0 % | 5 | 7 | 65 |
| BOND | **80.0 %** | **87.3 %** | **47.4 %** (852) | **87.0 %** | 0 | 14 | 18 |
| COMMODITY | **60.9 %** | **63.3 %** | **45.2 %** (9,215) | 63.3 % | 19 | **339** | 451 |
| FUTURES | 24.6 % | 52.1 % | 8.4 % (82) | 51.5 % | **140** | 17 | 10 |

Global: `label_drift` FAIL — `equity=14,474; index=3,744; bond=1,798; prediction_market=452; meme=119;
managed_futures=2`. `empty_category` FAIL — 2,641 rows.

## What this changes in the earlier boards

Three earlier figures came from the 3,500-row payload slice and understate the defect by one to two orders of
magnitude. Corrected in place:

- **EQUITY duplicates: 3 rows → 10,281 extra rows (71.0 % of the table).**
- **FOREX duplicates: unmeasured → 40,872 extra rows (63.2 %).**
- **CRYPTO duplicates: 3.0 % → 14.6 %**; bad-side stops **31 (slice) → 792 (table)**.

FUTURES is the one class that passes the volume gates — and still fails badly on brackets and timestamps.

## Not fixed here

- No row was rewritten, quarantined, or normalised. This is a **measurement** tool. The label drift, the duplicate
  mass and the bad-side stops all need their own repair with a backup first (`ejaguiar1_backups` is the documented
  pre-mutation target).
- `ejaguiar1_backtests` is unreachable from the stocks credential, so `backtest_coverage` / `backtest_outcomes` are
  SKIP unless `DB_USER_BACKTESTS` / `DB_PASS_BACKTESTS` are set. When they are set, the gate is expected to fail
  everywhere: 34.6 M rows with 99.8–99.9 % null PnL and 0 wins/0 losses, and **BOND and COMMODITY have no rows at all**.
- The thresholds are blunt on purpose. Tightening them (e.g. duplicate ≤ 2 %) should follow the dedupe fix, not
  precede it.
