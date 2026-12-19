# 2026-12-19: Trial accounting schema - hypothesis_id + rule_fingerprint (PROPOSED, not applied)

## Context
Fleet statistics (DSR's N, PBO's trial family, M_eff) cannot be audited because the same
hypothesis is retested across lanes under different names. The proposal: add
`hypothesis_id` + `rule_fingerprint` to `bt_backtest_runs` (and `hypothesis_id` to
`at_raw_picks`) so trials dedupe by rule identity, not by run row.

## Verdict on the proposal
- The IDEA is correct and is the single highest-value schema change for trial accounting.
- The pasted SQL is PostgreSQL-flavored and will NOT run on MySQL (our fleet DBs):
  `gen_random_uuid()` (MySQL: `UUID()`), `DATE_TRUNC` (MySQL: `DATE_FORMAT(x,'%Y-%m-01')`),
  `CREATE MATERIALIZED VIEW` (MySQL has none - use a VIEW or a scheduled table),
  nested aggregates (`AVG(POWER((x - AVG(x))...))` needs a subquery level).
- `MD5(...)` is fine in MySQL. Column types: use `CHAR(36)` for a UUID string.

## Proposed migration (MySQL 8, run manually after review - NOT applied by the agent)
```sql
-- 1) columns (idempotent check first: run each and ignore "Duplicate column" errors)
ALTER TABLE bt_backtest_runs ADD COLUMN rule_fingerprint VARCHAR(64) NULL,
                             ADD COLUMN hypothesis_id CHAR(36) NULL;
ALTER TABLE at_raw_picks     ADD COLUMN hypothesis_id CHAR(36) NULL;

-- 2) backfill the fingerprint (MySQL-compatible; same formula as the registry)
UPDATE bt_backtest_runs
SET rule_fingerprint = MD5(CONCAT_WS('|',
    COALESCE(params_json, ''), COALESCE(fill_method, 'close'),
    COALESCE(CAST(cost_bps AS CHAR), '26'), COALESCE(universe, 'all'),
    COALESCE(window, 'full'), COALESCE(data_sha, 'unknown')));

-- 3) one hypothesis_id per distinct fingerprint
UPDATE bt_backtest_runs r
JOIN (SELECT rule_fingerprint, UUID() AS hid
      FROM (SELECT DISTINCT rule_fingerprint FROM bt_backtest_runs) d) m
  ON m.rule_fingerprint = r.rule_fingerprint
SET r.hypothesis_id = m.hid;

-- 4) audit view: fleet N and per-class family M
CREATE OR REPLACE VIEW v_trial_accounting AS
SELECT COUNT(DISTINCT rule_fingerprint) AS fleet_N,
       COUNT(DISTINCT CASE WHEN asset_class = 'CRYPTO' THEN rule_fingerprint END) AS family_m_crypto,
       COUNT(DISTINCT CASE WHEN asset_class = 'EQUITY' THEN rule_fingerprint END) AS family_m_equity
FROM bt_backtest_runs;
```
Note: MySQL's `UPDATE ... JOIN` with a derived table containing `UUID()` assigns one
UUID per fingerprint row (correct), but re-running step 3 would REASSIGN ids - make it
idempotent by adding `WHERE r.hypothesis_id IS NULL` and excluding already-mapped
fingerprints in the derived table.

## Governance notes (from the adjudication, kept)
- Timestamp governance: split on `signal_timestamp`, never `recorded_at`/`entry_time`.
- OOS slice: `entry_date >= cut_date` on the FULL frame, never a rerun-on-reset frame.
- Every DB citation carries (namespace, snapshot_id, aggregation convention); never
  average `__class__` rollups with discovery rows.
- Golden path never feeds on: `at_strategy_stats` (empty), `__class__` rollup rows,
  the legacy 2-row `backtest_results`, or `at_large_backtest_results` without OOS flag.

## Status
PROPOSED ONLY. Applying DDL to production DBs needs the owner's explicit approval and
the credential path from the credential-handling skill. The agent has not touched MySQL.
