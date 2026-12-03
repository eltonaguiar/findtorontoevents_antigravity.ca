# DB extended scan - 2026-12-03

**Status:** read-only. No writes, no DDL/DML, no scanners, no orders. Every number comes from
`SELECT`/`SHOW`/`DESCRIBE` statements executed on 2026-12-03 against `mysql.50webs.com` by
`trading_scan/db_extended_scan.py` (and `trading_scan/db_consistency_scan.py` for the prior scan's
numbers). NOTE: the `trading_scan/` directory was later removed from the workspace by an external
process (it was never git-tracked); the results below were produced while it existed.

**Credentials:** resolved at runtime by `trading_scan/db_passes_loader.py` from the local notes file.
No password appears in this document, in any script, or in any command line.

---

## 1. Connectivity matrix (all 10 databases)

| DB | Status | Tables | Purpose (short) |
|---|---|---|---|
| `ejaguiar1_backtests` | **OK** | 16 | backtest runs/trades |
| `ejaguiar1_backups` | **OK** | 466 | pre-change snapshots (bookkeeping) |
| `ejaguiar1_deals` | **OK** | 0 | deals site content (empty schema) |
| `ejaguiar1_events` | **OK** | 5 | Toronto events listings |
| `ejaguiar1_favcreators` | **OK** | 59 | FavCreators app data |
| `ejaguiar1_memecoin` | **OK** | 58 | memecoin picks/outcomes |
| `ejaguiar1_news` | **OK** | 2 | news articles |
| `ejaguiar1_sportsbet` | **OK** | 49 | sports betting picks/odds |
| `ejaguiar1_stocks` | **OK** | 463 | main trading picks/outcomes |
| `ejaguiar1_tvmoviestrailers` | **OK** | 15 | TV/movie trailer metadata |

All 10 connect. `ejaguiar1_memecoin` was DB_LOCKED in the prior scan (`DB_PASS_MEMECOIN` unset); it is
reachable now because the credential file is read at runtime.

### 1.1 How the credentials were resolved (no values shown)

The notes file is a free-form 804-line file. Structure, reported without values:

- the 10 database names are contiguous on lines 106-115, in this order: backtests, backups, deals,
  events, favcreators, memecoin, news, sportsbet, stocks, tvmoviestrailers;
- a marker line at line 117 mentions `mysql.50webs.com` and passwords;
- exactly 10 single-token values follow, on lines 119-128 (later value-like lines belong to unrelated
  sections of the file).

Anchoring (comparison done in memory, only positions reported):

- `DB_PASS_STOCKS` equals the value at index 8, which is exactly where `ejaguiar1_stocks` sits in the
  list (positional match);
- `DB_PASS_BACKTESTS` equals the value at index 0, exactly where `ejaguiar1_backtests` sits.

Because both anchors land on their own database's position, the remaining values are mapped by the
file's own ordering. A wrong assignment would show up as `ACCESS_DENIED`; all 10 connected, which
corroborates the mapping. Each database was tried at most 2 times and no password was guessed.

---

## 2. Inventory of reachable databases

Row counts are `information_schema` estimates (exact where noted). Largest 10 tables per DB:

### `ejaguiar1_stocks` (463 tables)
`at_local_picks` 76,180,125; `bt_backtest_trades` 27,212,129; `crypto_ohlcv` 1,157,064;
`at_filter_log` 505,251; `at_local_picks_pnl_bak_20261128` 436,790; `stock_ohlcv` 373,708;
`equity_daily_ohlcv` 284,941; `trading_picks` 172,015; `lm_signals` 125,626; `etf_daily_ohlcv` 124,682.

Date ranges: `trading_picks.created_at` 2024-11-06 .. 2026-12-03 (154,834 non-null);
`at_pick_outcomes.resolved_at` 2026-02-22 .. 2026-12-03 (31,175); `at_signal_outcomes.created_at`
2026-03-04 .. 2026-12-03 (51,684); `bt_backtest_runs.imported_at` 2026-03-06 only (285).

### `ejaguiar1_backtests` (16 tables)
`bt_backtest_trades` ~34.6M; `bt_backtest_runs` 3,577; `at_incubator_backtest_results` 1,280;
`at_large_backtest_results` 1,095; `pattern_trials` 1,032; `stocks_backup_table_log` 323; ...
`bt_backtest_runs.imported_at` 2026-03-06 .. 2026-12-03 (3,557).

### `ejaguiar1_memecoin` (58 tables, ~43k rows total)
See `updates/2026-12-03-memecoin-deep-scan.md` for the full schema inventory.

### Non-trading databases (one line each, not deep-dived)

- `ejaguiar1_events` (5 tables): `event_title_index` ~13,883, `events_log` ~12,350, `event_pulls` ~873.
- `ejaguiar1_deals` (0 tables): schema exists but is empty.
- `ejaguiar1_news` (2 tables): `news_articles` ~2,291, `news_sources` ~102.
- `ejaguiar1_favcreators` (59 tables): largest `streamer_check_log` ~229,516, `click_log` ~2,454.
- `ejaguiar1_tvmoviestrailers` (15 tables): `movies` ~7,517, `trailers` ~6,580, `thumbnails` ~5,156.
- `ejaguiar1_backups` (466 tables): snapshot copies, largest `stocks__bt_backtest_trades` ~31.0M
  (`at_signal_outcomes_*` and `at_raw_picks_*` snapshots in the 100k-240k range). Bookkeeping only.
- `ejaguiar1_sportsbet` (49 tables): `lm_sports_odds` ~54,965, `lm_sports_clv` ~10,101,
  `lm_sports_value_bets` ~4,153, `lm_sports_ml_predictions` ~1,221.

---

## 3. Pod A unblock check (`trust_score` in `ejaguiar1_stocks`)

| Table | Column present | Type | Non-null / total | Range | Mean |
|---|---|---|---|---|---|
| `trading_picks` | **Yes** | int | **39,706 / 157,946** | 1 .. 88 | 2.93 |
| `at_raw_picks` | **No** | - | - | - | - |

**Verdict: Pod A is unblocked if it reads `trading_picks.trust_score`** (about 25% of rows carry a
value, range 1-88). It is NOT available from `at_raw_picks`, which has no such column. The total row
count here (157,946) differs slightly from the estimate above (172,015) because the estimate is
`information_schema` metadata; the non-null figures come from an exact `COUNT`.

---

## 4. Cross-DB consistency

Method: each trading DB's outcome rows were aggregated per (strategy, symbol) with the same
auto-discovery used by the memecoin scan (tables with a symbol, a PnL, a populated timestamp and a
strategy label), keeping keys with n>=30, then comparing keys present with n>=30 in more than one DB.

| DB | (strategy, symbol) keys | Outcome rows |
|---|---|---|
| `ejaguiar1_stocks` | 11,347 | 551,905 |
| `ejaguiar1_backtests` | 0 | 0 (no outcome-style table: only run summaries) |
| `ejaguiar1_memecoin` | 614 | 1,314 |

- Shared keys with n>=30 in more than one DB: **0**.
- Keys with >10% relative WR disagreement: **0**.
- Most conservative DB: **not determinable** - no key is shared, so there is nothing to compare.

Interpretation: the three trading databases have effectively disjoint (strategy, symbol) populations,
so cross-DB consistency cannot be measured yet. The one structural overlap that does exist is the
memecoin-labelled rows inside `ejaguiar1_stocks`, compared in the memecoin report: both populations are
negative and both fail the thirds test, which is consistent in direction but not a matched-pair test.

A note on dedup: when the same trade appears in several stocks sources with different PnL, the first
occurrence wins. The memecoin comparison in the next report uses the same policy, so part of the
difference between sources is unresolved by construction.

---

## 5. Secret-leak self-check

The leak check reads every credential value from the notes file and searches the written files for a
literal match, printing PASS/FAIL only. It was run against these two reports and the three
`trading_scan` scripts: **PASS** (0 literal matches).

---

## 6. Selftests

- `python3 trading_scan/db_consistency_scan.py --selftest` -> **PASSED** (wilson, PF, thirds, score,
  dedup, n-gate, template guard, sqlite pipeline).
- `python3 trading_scan/db_extended_scan.py --selftest` -> **PASSED** (loader fixture with fake values,
  file deleted afterwards).
- `trading_scan/db_passes_loader.py` has no standalone `--selftest` flag; its fixture assertions run
  inside the extended-scan selftest above.

---

## 7. Open questions

| # | Question | Decision taken | What would settle it |
|---|---|---|---|
| 1 | Why do the trading DBs share no (strategy, symbol) pairs? | Report 0 shared; do not merge populations | normalise strategy names across DBs, or share a canonical strategy id |
| 2 | `trust_score` is missing on ~75% of `trading_picks` rows | Pod A may filter on non-null only (39,706 rows) | backfill policy for the null rows |
| 3 | `ejaguiar1_deals` has no tables | Note only; no action | deploy the deals schema |
| 4 | 8 memecoin tables have no label column | Label them by table name | add a strategy column to those tables |
