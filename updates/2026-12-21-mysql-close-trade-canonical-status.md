# DB Freshness Guardian: mysql_close_trade emitted legacy `WON` status

**Date:** 2026-12-21
**Files:** `audit_trail/mysql_client.py`, `tests/test_mysql_close_trade_canonical_status.py`
**Workflow:** `.github/workflows/db-freshness-guardian.yml` (hourly + push)
**Failing CI run:** 50767989040

## What was broken

The `status_standardization` check in `tools/db_freshness_check.py` was RED:

```
"check": "status_standardization",
"status": "RED",
"non_canonical": {"WON": 2},
"n_non_canonical": 2
```

The two rows in `mysql.50webs.com` / `ejaguiar1_stocks.trading_picks` were:

| id | symbol | direction | pnl_pct | status | exit_reason | closed_at | updated_at |
|---|---|---|---|---|---|---|---|
| `inverse_luxalgo_confluence::AVAXUSDT::2026-05-23` | AVAXUSDT | SHORT | 0.0235 | WON | TP_HIT_RESOLVED | 2026-12-21 05:06:46 | 2026-12-21 09:02:02 |
| `inverse_luxalgo_confluence::STXUSDT::2026-06-01` | STXUSDT | SHORT | 0.0529 | WON | TP_HIT_RESOLVED | 2026-12-21 05:06:46 | 2026-12-21 09:02:02 |

Canonical statuses are `TP_HIT`, `SL_HIT`, `LOST`, `EXPIRED`, `TIME_EXIT`,
`ACTIVE`, `OPEN` (`tools/standardize_statuses.py`,
`tools/db_freshness_check.py::CANONICAL_STATUSES`).

Root cause: `audit_trail/mysql_client.py::mysql_close_trade` is the primary
trading_picks close path used by
`alpha_engine/outcome_resolver.py::_sync_resolved_to_mysql_trading_picks`.
It mapped TP exits to the legacy status `WON` (three assignments: TP branch,
SL-contradiction branch, generic positive-PnL branch). The fallback raw-UPDATE
path in `outcome_resolver.py` already used `canonical_status_for_pick()`
(whose docstring describes this exact recurring RED), but the primary
`mysql_close_trade` path never did — so each resolver pass re-seeded `WON`
faster than `standardize_statuses.py` cleanup could remove it.

## What changed

### 1. DB rows standardized (production data)

Backed up the 2 rows first:

- `ejaguiar1_backups.trading_picks_noncanonical_backup_20261221_0920` (2 rows,
  full JSON row included)
- local snapshot: `trading_picks_won_pre_standardize_20261221.json`

Then ran `python tools/standardize_statuses.py --apply`:

```
WON          → TP_HIT      (pnl_pct > 0                   )       2 rows
✅ 2 rows updated across 1 rules
✅ All statuses are now canonical!
```

Both rows now have `status='TP_HIT'`, `pnl_pct` preserved (0.0235 / 0.0529),
`exit_reason='TP_HIT_RESOLVED (STATUS_STANDA'` (column truncates the
appended `STATUS_STANDARDIZED` tag at 32 chars), `updated_at=2026-12-21 09:24:31`.

### 2. Code fix — canonical statuses from `mysql_close_trade`

`audit_trail/mysql_client.py::mysql_close_trade` now mirrors
`alpha_engine/outcome_resolver.py::canonical_status_for_pick`:

| exit reason | pnl_pct | old status | new status |
|---|---|---|---|
| TP / TP_HIT / TP_HIT_RESOLVED / TP1_HIT / TP2_HIT | >= 0 | `WON` | `TP_HIT` |
| TP / TP_HIT / TP_HIT_RESOLVED / TP1_HIT / TP2_HIT | < 0 | `LOST` | `LOST` |
| SL / SL_HIT / SL_HIT_RESOLVED / STOP_LOSS / ATR_TRAIL / TRAIL / TRAIL_SL | <= 0 | `LOST` | `SL_HIT` |
| SL / SL_HIT / SL_HIT_RESOLVED / STOP_LOSS / ATR_TRAIL / TRAIL / TRAIL_SL | > 0 | `WON` | `TIME_EXIT` |
| TIME_EXIT / MAX_HOLD / EXPIRED / FORCE_CLOSED_TOXIC | any | `EXPIRED` | `EXPIRED` |
| anything else | > 0 | `WON` | `TIME_EXIT` |
| anything else | < 0 | `LOST` | `LOST` |
| anything else | == 0 / NULL | `EXPIRED` | `EXPIRED` |

### 3. Regression test

`tests/test_mysql_close_trade_canonical_status.py` captures the status
parameter passed to `_execute_with_retry` by `mysql_close_trade()` and asserts:

- every case emits a canonical status and never `WON`;
- `mysql_close_trade` agrees with `outcome_resolver.canonical_status_for_pick`;
- the exact `TP_HIT_RESOLVED` / pnl=0.0529 row shape from CI 50767989040 maps to
  `TP_HIT`.

Verified the test fails against the pre-fix `audit_trail/mysql_client.py`:
17 failed, 12 passed; after the fix: 72 passed together with
`tests/test_outcome_resolver_v2.py` and
`tests/test_at_raw_picks_open_status_2026_10_18.py`.

## Verification

Post-fix `tools/db_freshness_check.py`:

- `status_standardization`: **GREEN** (`non_canonical: {}`, `n_non_canonical: 0`)
- `resolver_outputs`: GREEN
- `signal_outcomes`: GREEN
- `intrabar_resolution`: GREEN
- `backtests`: GREEN
- `live_picks`: YELLOW (234.6 minutes stale; last active pick 2026-12-21 05:30:07)
- **overall: YELLOW** (exit 1) — the only non-GREEN check is the pre-existing
  `live_picks` staleness (it was already YELLOW at 230.3 minutes before the
  fix); the RED `status_standardization` gate that failed CI 50767989040 is
  GREEN.
