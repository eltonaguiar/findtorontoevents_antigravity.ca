#!/usr/bin/env python3
"""
build_clean_ledger_v2.py
========================
Creates a deduplicated, source-banned, split-adjusted clean ledger
for analytics.

Tables produced:
  - ejaguiar1_stocks.trading_picks_v2
  - ejaguiar1_stocks.at_pick_outcomes_v2

Usage:
  python tools/build_clean_ledger_v2.py          # dry-run (default)
  python tools/build_clean_ledger_v2.py --execute  # apply changes
"""

import argparse
import hashlib
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta

import pymysql

# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------
def get_conn(autocommit=False):
    from tools.db_env import get_stocks_creds

    # db_env returns connect_timeout/read_timeout (and now write_timeout) itself.
    # Passing them again here raised "got multiple values for keyword argument
    # 'connect_timeout'" on every call, which is why this builder silently stopped
    # rebuilding at_pick_outcomes_v2 while at_pick_outcomes kept resolving.
    creds = dict(get_stocks_creds())
    for _k in ("connect_timeout", "read_timeout", "write_timeout",
               "charset", "cursorclass", "autocommit"):
        creds.pop(_k, None)
    conn = pymysql.connect(
        **creds,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=30,
        read_timeout=300,
        write_timeout=300,
    )
    conn.autocommit(autocommit)
    return conn


BANNED_SOURCES = ("Predictions", "sandbox_opposite", "rapid_fire", "incubator_gainer")

# Forward flag classification
# forward_test_only = 1 for live shadow/paper origin source systems
# Removed 2026-12-19 (PR #2472 review + correction): dna_winner_picks,
# dna_rapid_fire_mutations, dna_confluence_mutations, signal_engine_mutations
# -- alias cleanup: genome mutation files reach the ledger relabelled to
# "genome_mutations" by alpha_engine/isolated_signal_integrator.py (already in
# this tuple), so the dna_* names duplicate it. Live read 2026-12-19 however
# shows rows still carry those labels (dna_winner_picks 387,
# dna_rapid_fire_mutations 271, signal_engine_mutations 150,
# dna_confluence_mutations 14); they will lose the forward flag until their
# writers are relabelled upstream -- accepted, not hidden.
# forward_signals / incubator_fwd -- single canonical label (2026-12-19,
# follow-up to PR #2472): both names labelled the same live forward-paper
# file/scanner (incubator/backtest_team/forward_signal_scanner.py writes
# forward_signals.json / the forward_signals DB table; aggregators read it
# as incubator_fwd -- cross_aggregation/aggregator.py:129 +
# signal_recorder/system_scanner.py:42). Canonical: incubator_fwd, the only
# name emitted by FORWARD_TEST_SOURCE_SYSTEMS below. forward_signals is its
# DB-table/file alias, accepted as INPUT ONLY via SOURCE_SYSTEM_ALIASES
# (populate_forward_flags normalises rp.source_system through that map in
# SQL) -- so existing forward_signals-labelled rows (435) keep the forward
# flag without the tuple carrying two names. Its other literal uses are
# JSON keys / the SQLite table name, not source_system values, and are
# untouched (see PR body). Live counts at the 2026-12-19 read: incubator_fwd
# 964 rows, forward_signals 435 rows; after consolidation both sets are
# flagged under the one canonical label (classification unchanged).
# alpha_engine stays: many alpha_engine/*.py modules emit
# "source_system": "alpha_engine" and mysql_trading_sync defaults to it.
FORWARD_TEST_SOURCE_SYSTEMS = (
    "prediction_market_agents",
    "multi_asset_copytrader",
    "multi_asset_cot",
    "cta_replicator",
    "futures_tsmom_winner",
    "forex_copy_trader",
    "commodity_cross_momentum_winner",
    "etf_risk_parity",
    "fx_overnight_reversal",
    "fx_cot_extremes",
    "fx_carry_vix_regime",
    "etf_vix_term_structure",
    "bond_tlt_trend_vol_scaled",
    "funding_rate_arb",
    "academic_tsmom_volscaled",
    "proven_edge",
    "prediction_market_consensus",
    "ml_strategy_reviver",
    "ml_strategy_reviver_inverse",
    "genome",
    "genome_mutations",
    "genome_mutation_lab",
    "mutation_lab",
    "battleground_luxalgo",
    "battleground",
    "luxalgo_filters",
    "regime_terminal",
    "feature_signals",
    "alpha_engine",
    "incubator_fwd",
    "incubator_battleground",
)

# Input aliases -> canonical source_system. Accepted on read so legacy rows
# keep their classification; never emitted in FORWARD_TEST_SOURCE_SYSTEMS.
# forward_signals is the DB-table/file name for the same scanner whose
# aggregator-facing (canonical) label is incubator_fwd.
SOURCE_SYSTEM_ALIASES = {
    "forward_signals": "incubator_fwd",
}

# forward_validated = 1 for source systems with strategy-level ledger evidence
FORWARD_VALIDATED_SOURCE_SYSTEMS = (
    "copy_trader_intel",
)

CLEAN_STATUSES = (
    "CLEAN",
    "BANNED_SOURCE",
    "BACKFILL_CORRUPT",
    "DUPLICATE",
    "SPLIT_AFFECTED",
    "STALE_RESOLVED",
)


# MySQL client errors that mean the connection died mid-statement, not that the
# SQL is wrong. 2006 = server has gone away, 2013 = lost connection during query.
# Both have been observed on mysql.50webs.com (see populate_pick_outcomes_v2).
LOST_CONNECTION_ERRNOS = (2006, 2013)

# Total attempts per statement, and the wait before each retry.  A single
# immediate retry just re-ran the statement into the same dead socket: the
# remote host (mysql.50webs.com) drops connections under load and needs a
# moment before it accepts the reconnect.
RETRY_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = (1.0, 2.0)


def run_sql(cursor, sql, dry_run, label="", retries=None, sleeper=None):
    """Execute or print a SQL statement.

    Retries a lost connection (2006/2013) with a growing backoff after
    ``connection.ping(reconnect=True)``.  Safe here because --execute runs with
    autocommit=True (every statement self-commits) and the whole builder is
    idempotent (it drops and recreates both v2 tables).  Only statements that
    do not depend on TEMPORARY tables go through run_sql; the fuzzy DELETE uses
    the _dirty_keys temp table and therefore keeps its own direct execute.

    ``retries`` (extra attempts, default RETRY_ATTEMPTS - 1) and ``sleeper``
    (default time.sleep) exist so tests can pin the retry shape without waiting.
    """
    if dry_run:
        preview = sql.strip().replace("\n", " ")[:180]
        print(f"[DRY-RUN] {label}: {preview}...")
        return 0
    attempts = (retries + 1) if retries is not None else RETRY_ATTEMPTS
    sleeper = sleeper or time.sleep
    for attempt in range(1, attempts + 1):
        try:
            cursor.execute(sql)
            return cursor.rowcount
        except pymysql.err.OperationalError as e:
            code = e.args[0] if e.args else None
            if code not in LOST_CONNECTION_ERRNOS or attempt == attempts:
                raise
            wait = RETRY_BACKOFF_SECONDS[min(attempt - 1,
                                             len(RETRY_BACKOFF_SECONDS) - 1)]
            print(f"  WARN {label}: MySQL {code} (lost connection); "
                  f"reconnecting and retrying in {wait:g}s "
                  f"(attempt {attempt + 1}/{attempts})")
            cursor.connection.ping(reconnect=True)
            sleeper(wait)


def _escape_workflow_command(text):
    """Escape data for a GitHub Actions workflow command (::error ... ::)."""
    return (str(text).replace("%", "%25")
            .replace("\r", "%0D")
            .replace("\n", "%0A"))


def failure_annotation(exc):
    """One ``::error title=...`` line naming the real cause of a failed rebuild.

    Without it a rebuild failure (run 51987438303, 2026-12-26) showed only a
    traceback in the log and nothing in the annotations view.
    """
    if isinstance(exc, pymysql.err.MySQLError) and exc.args:
        code = exc.args[0]
        detail = exc.args[1] if len(exc.args) > 1 else ""
        title = f"clean-ledger-v2 rebuild failed: MySQL {code}"
        body = f"MySQL {code}: {detail}"
    else:
        title = f"clean-ledger-v2 rebuild failed: {type(exc).__name__}"
        body = f"{type(exc).__name__}: {exc}"
    return f"::error title={_escape_workflow_command(title)}::" \
           f"{_escape_workflow_command(body)}"


# ---------------------------------------------------------------------------
# trading_picks_v2
# ---------------------------------------------------------------------------
def create_trading_picks_v2(cursor, dry_run):
    drop = "DROP TABLE IF EXISTS trading_picks_v2"
    run_sql(cursor, drop, dry_run, "DROP")

    create = """
    CREATE TABLE trading_picks_v2 (
      `id` char(36) NOT NULL,
      `aggregation_run_id` char(36) NOT NULL,
      `source_system` varchar(100) NOT NULL,
      `symbol` varchar(50) NOT NULL,
      `asset_class` enum('CRYPTO','FOREX','EQUITY','PENNY_STOCK','MEMECOIN','SPORTS','FUTURES','ETF','COMMODITY','BOND','UNKNOWN') NOT NULL DEFAULT 'UNKNOWN',
      `direction` enum('LONG','SHORT') NOT NULL,
      `entry_price` decimal(18,8) DEFAULT NULL,
      `take_profit` decimal(18,8) DEFAULT NULL,
      `stop_loss` decimal(18,8) DEFAULT NULL,
      `risk_reward` decimal(10,4) DEFAULT NULL,
      `confidence` decimal(5,4) DEFAULT NULL,
      `strategy` varchar(200) DEFAULT NULL,
      `raw_payload` json DEFAULT NULL,
      `signal_timestamp` datetime DEFAULT NULL,
      `recorded_at` datetime NOT NULL,
      `dedup_hash` char(64) DEFAULT NULL,
      `was_stale` tinyint(1) DEFAULT '0',
      `was_banned` tinyint(1) DEFAULT '0',
      `was_demoted` tinyint(1) DEFAULT '0',
      `was_wr_suppressed` tinyint(1) DEFAULT '0',
      `created_by` varchar(50) DEFAULT 'aggregator',
      `status` enum('OPEN','WON','LOST','EXPIRED','CLOSED','ABANDONED') DEFAULT NULL,
      `exit_price` decimal(18,8) DEFAULT NULL,
      `exit_reason` varchar(50) DEFAULT NULL,
      `pnl_pct` decimal(10,4) DEFAULT NULL,
      `closed_at` datetime DEFAULT NULL,
      `reverse_split_affected` tinyint(1) NOT NULL DEFAULT '0',
      `clean_status` enum('CLEAN','BANNED_SOURCE','BACKFILL_CORRUPT','DUPLICATE','SPLIT_AFFECTED','STALE_RESOLVED') NOT NULL DEFAULT 'CLEAN',
      `dedup_group_id` varchar(64) DEFAULT NULL,
      PRIMARY KEY (`id`),
      KEY `source_system` (`source_system`),
      KEY `symbol` (`symbol`),
      KEY `asset_class` (`asset_class`),
      KEY `signal_timestamp` (`signal_timestamp`),
      KEY `clean_status` (`clean_status`),
      KEY `recorded_at` (`recorded_at`),
      KEY `strategy` (`strategy`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """
    run_sql(cursor, create, dry_run, "CREATE trading_picks_v2")
    if not dry_run:
        print("Created trading_picks_v2")


def populate_trading_picks_v2(cursor, dry_run):
    sql = """
    INSERT INTO trading_picks_v2
    SELECT *, 'CLEAN', NULL
    FROM at_raw_picks
    """
    n = run_sql(cursor, sql, dry_run, "INSERT")
    if not dry_run:
        print(f"Populated trading_picks_v2: {n} rows")


def mark_banned_source(cursor, dry_run):
    sql = f"""
    UPDATE trading_picks_v2
    SET clean_status = 'BANNED_SOURCE'
    WHERE clean_status = 'CLEAN'
      AND (was_banned = 1
           OR source_system IN {BANNED_SOURCES})
    """
    n = run_sql(cursor, sql, dry_run, "BANNED_SOURCE")
    if not dry_run:
        print(f"  BANNED_SOURCE: {n} rows")


def mark_backfill_corrupt(cursor, dry_run):
    sql = """
    UPDATE trading_picks_v2
    SET clean_status = 'BACKFILL_CORRUPT'
    WHERE clean_status = 'CLEAN'
      AND (exit_reason LIKE '%BACKFILL%'
           OR ABS(pnl_pct) > 1000)
    """
    n = run_sql(cursor, sql, dry_run, "BACKFILL_CORRUPT")
    if not dry_run:
        print(f"  BACKFILL_CORRUPT: {n} rows")


def mark_split_affected(cursor, dry_run):
    sql = """
    UPDATE trading_picks_v2
    SET clean_status = 'SPLIT_AFFECTED'
    WHERE clean_status = 'CLEAN'
      AND reverse_split_affected = 1
    """
    n = run_sql(cursor, sql, dry_run, "SPLIT_AFFECTED")
    if not dry_run:
        print(f"  SPLIT_AFFECTED: {n} rows")


def mark_stale_resolved(cursor, dry_run):
    sql = """
    UPDATE trading_picks_v2
    SET clean_status = 'STALE_RESOLVED'
    WHERE clean_status = 'CLEAN'
      AND status = 'ABANDONED'
      AND exit_reason = 'STALE_TIMEOUT'
    """
    n = run_sql(cursor, sql, dry_run, "STALE_RESOLVED")
    if not dry_run:
        print(f"  STALE_RESOLVED: {n} rows")


def mark_duplicates(cursor, dry_run):
    """
    Same (symbol, direction, DATE(signal_timestamp)) within 1h window.
    Keep only the first (lowest recorded_at), mark rest as DUPLICATE.
    Done in Python for clarity and to avoid heavy self-joins on the remote DB.
    """
    if dry_run:
        print("[DRY-RUN] DUPLICATE: would fetch CLEAN rows and compute in Python")
        return 0

    cursor.execute("""
        SELECT id, symbol, direction, signal_timestamp, recorded_at
        FROM trading_picks_v2
        WHERE clean_status = 'CLEAN'
    """)
    rows = cursor.fetchall()

    def _parse_dt(val):
        if val is None:
            return None
        if isinstance(val, str):
            if val.startswith("0000-00-00"):
                return None
            return datetime.strptime(val, "%Y-%m-%d %H:%M:%S")
        return val

    # Group by (symbol, direction, day)
    groups = defaultdict(list)
    for r in rows:
        ts = _parse_dt(r["signal_timestamp"])
        if ts is None:
            continue
        groups[(r["symbol"], r["direction"], ts.date())].append({
            "id": r["id"],
            "ts": ts,
            "recorded_at": _parse_dt(r["recorded_at"]),
        })

    duplicate_ids = []
    for key, items in groups.items():
        items.sort(key=lambda x: (x["recorded_at"], x["id"]))
        keepers = [items[0]]
        for item in items[1:]:
            is_dup = any(
                abs(item["ts"] - k["ts"]) <= timedelta(hours=1)
                for k in keepers
            )
            if is_dup:
                group_hash = hashlib.md5(
                    f"{key[0]}|{key[1]}|{key[2]}".encode()
                ).hexdigest()[:16]
                duplicate_ids.append((item["id"], group_hash))
            else:
                keepers.append(item)

    total_updated = 0
    batch_size = 500
    for i in range(0, len(duplicate_ids), batch_size):
        batch = duplicate_ids[i:i + batch_size]
        ids = [x[0] for x in batch]
        # Build a CASE mapping for dedup_group_id
        case_parts = []
        for _id, gid in batch:
            case_parts.append(f"WHEN '{_id}' THEN '{gid}'")
        case_sql = "CASE id " + " ".join(case_parts) + " END"
        fmt = ",".join(f"'{x}'" for x in ids)
        sql = f"""
        UPDATE trading_picks_v2
        SET clean_status = 'DUPLICATE',
            dedup_group_id = {case_sql}
        WHERE id IN ({fmt})
        """
        cursor.execute(sql)
        total_updated += cursor.rowcount

    print(f"  DUPLICATE: {total_updated} rows ({len(duplicate_ids)} computed)")
    return total_updated


# ---------------------------------------------------------------------------
# at_pick_outcomes_v2
# ---------------------------------------------------------------------------
def create_pick_outcomes_v2(cursor, dry_run):
    drop = "DROP TABLE IF EXISTS at_pick_outcomes_v2"
    run_sql(cursor, drop, dry_run, "DROP")

    create = """
    CREATE TABLE at_pick_outcomes_v2 (
      `pick_id` varchar(100) NOT NULL,
      `symbol` varchar(50) DEFAULT NULL,
      `strategy` varchar(200) DEFAULT NULL,
      `asset_class` varchar(20) DEFAULT NULL,
      `status` enum('OPEN','WON','LOST','EXPIRED','FLAT') NOT NULL,
      `resolution_method` enum('TP_HIT','SL_HIT','TIME_EXPIRED','MANUAL') DEFAULT NULL,
      `pnl_pct` decimal(10,4) DEFAULT NULL,
      `resolved_at` datetime DEFAULT NULL,
      `resolver_version` varchar(20) DEFAULT NULL,
      `forward_test_only` tinyint(1) DEFAULT '0',
      `forward_validated` tinyint(1) DEFAULT '0',
      `_gated_forward_test_isolated` tinyint(1) DEFAULT '0',
      `market_regime_id` enum('BULL','BEAR','SIDEWAYS','HIGH_VOL','RISK_OFF','UNKNOWN') NOT NULL DEFAULT 'UNKNOWN',
      `sector` varchar(64) DEFAULT NULL,
      `volatility_atr` decimal(10,4) DEFAULT NULL,
      `execution_slippage_pct` decimal(8,4) DEFAULT NULL,
      PRIMARY KEY (`pick_id`),
      KEY `strategy` (`strategy`),
      KEY `asset_class` (`asset_class`),
      KEY `status` (`status`),
      KEY `resolved_at` (`resolved_at`),
      KEY `resolver_version` (`resolver_version`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """
    run_sql(cursor, create, dry_run, "CREATE at_pick_outcomes_v2")
    if not dry_run:
        print("Created at_pick_outcomes_v2")


def populate_pick_outcomes_v2(cursor, dry_run):
    """
    Copy from at_pick_outcomes excluding:
      1. Zero-PnL FLAT rows (1,034 known bad)
      2. Toxic resolver_version = 'signflip_purge_20260'
      3. Rows whose corresponding at_raw_picks row is not CLEAN.
    """
    # Basic exclusions
    # Explicit column list: `SELECT *` broke the moment the source table gained
    # columns (MySQL 1136: column count doesn't match value count). Naming the
    # columns keeps the copy working through schema drift.
    _COLS = ("pick_id, symbol, strategy, asset_class, status, resolution_method, "
             "pnl_pct, resolved_at, resolver_version, forward_test_only, "
             "forward_validated, _gated_forward_test_isolated, market_regime_id, "
             "sector, volatility_atr, execution_slippage_pct")
    sql = f"""
    INSERT INTO at_pick_outcomes_v2 ({_COLS})
    SELECT {_COLS} FROM at_pick_outcomes
    WHERE NOT (pnl_pct = 0 AND status = 'FLAT')
      AND resolver_version != 'signflip_purge_20260'
    """
    n = run_sql(cursor, sql, dry_run, "INSERT outcomes")
    if not dry_run:
        print(f"Inserted {n} rows after basic exclusions")

    # Remove direct-linked dirty picks (pick_id = raw_picks.id)
    del_direct = """
    DELETE po FROM at_pick_outcomes_v2 po
    INNER JOIN trading_picks_v2 rp ON po.pick_id = rp.id
    WHERE rp.clean_status != 'CLEAN'
    """
    n1 = run_sql(cursor, del_direct, dry_run, "DELETE direct-linked dirty")
    if not dry_run:
        print(f"  Removed {n1} direct-linked dirty outcomes")

    # Remove fuzzy-linked dirty picks (symbol + strategy + same day).
    # We use a temp table of dirty keys to avoid a massive self-join.
    if dry_run:
        print("[DRY-RUN] Would build temp dirty_keys table and DELETE fuzzy-linked dirty outcomes")
        return

    cursor.execute("""
        CREATE TEMPORARY TABLE _dirty_keys (
            symbol VARCHAR(50) COLLATE utf8mb4_unicode_ci,
            strategy VARCHAR(200) COLLATE utf8mb4_unicode_ci,
            dt DATE,
            KEY(symbol, strategy, dt)
        ) ENGINE=MEMORY
    """)
    cursor.execute("""
        INSERT INTO _dirty_keys
        SELECT DISTINCT symbol, strategy, DATE(signal_timestamp)
        FROM trading_picks_v2
        WHERE clean_status != 'CLEAN'
          AND signal_timestamp IS NOT NULL
    """)
    # at_pick_outcomes_v2 was DROP+CREATE'd this run, so it has no InnoDB
    # statistics yet. With no stats the optimizer picks a pathological plan for
    # the DELETE below: it drives from the 20k-row TEMPORARY MEMORY table
    # _dirty_keys and probes at_pick_outcomes_v2 by its single-column
    # `strategy` index (~48 rows per probe), which takes 60-90 s and lets the
    # remote mysql.50webs.com connection die mid-DELETE. The next statement
    # (the forward-flags UPDATE) then fails with
    #   (2013, 'Lost connection to MySQL server during query')
    # which is what killed the scheduled Clean Ledger v2 Rebuild runs on
    # 2026-12-18/19/21/22 (reproduced locally 2026-12-22: DELETE 60-89 s,
    # UPDATE failing at 0.00 s). ANALYZE TABLE refreshes the stats (0.04 s) and
    # makes the optimizer drive from at_pick_outcomes_v2 using _dirty_keys'
    # (symbol, strategy, dt) key: 0.06 s. STRAIGHT_JOIN pins that join order
    # even if stats are unavailable, measured 0.11 s.
    cursor.execute("ANALYZE TABLE at_pick_outcomes_v2")
    cursor.execute("""
        DELETE po FROM at_pick_outcomes_v2 po
        STRAIGHT_JOIN _dirty_keys dk
          ON po.symbol = dk.symbol
         AND po.strategy = dk.strategy
         AND DATE(po.resolved_at) = dk.dt
    """)
    n2 = cursor.rowcount
    print(f"  Removed {n2} fuzzy-linked dirty outcomes")
    # Temp table auto-drops on connection close; explicit drop can timeout
    # on flaky remote connections so we skip it.


# ---------------------------------------------------------------------------
# Forward flag population
# ---------------------------------------------------------------------------
def populate_forward_flags(cursor, dry_run):
    """
    Populate forward_test_only and forward_validated flags in at_pick_outcomes_v2
    based on source_system lineage.
    
    Semantic rule:
    - forward_test_only = 1 for live shadow/paper origin (real-time tracking sources)
    - forward_validated = 1 for strategy-level ledger evidence (not resolution_method)
    """
    # Build CASE expressions for forward_test_only.
    # Normalise aliased source_system values to their canonical label first
    # (forward_signals -> incubator_fwd), so the canonical tuple stays single-
    # label while legacy-labelled rows keep the forward flag.
    _alias_case = "rp.source_system"
    if SOURCE_SYSTEM_ALIASES:
        _when = " ".join(
            f"WHEN '{alias}' THEN '{canon}'"
            for alias, canon in SOURCE_SYSTEM_ALIASES.items()
        )
        _alias_case = f"CASE rp.source_system {_when} ELSE rp.source_system END"
    ft_systems = ",".join(f"'{s}'" for s in FORWARD_TEST_SOURCE_SYSTEMS)
    fv_systems = ",".join(f"'{s}'" for s in FORWARD_VALIDATED_SOURCE_SYSTEMS)
    
    sql = f"""
    UPDATE at_pick_outcomes_v2 po
    INNER JOIN trading_picks_v2 rp ON po.pick_id = rp.id
    SET 
        po.forward_test_only = CASE WHEN ({_alias_case}) IN ({ft_systems}) THEN 1 ELSE 0 END,
        po.forward_validated = CASE WHEN rp.source_system IN ({fv_systems}) THEN 1 ELSE 0 END
    WHERE po.forward_test_only = 0 OR po.forward_validated = 0
    """
    n = run_sql(cursor, sql, dry_run, "UPDATE forward flags")
    if not dry_run:
        print(f"  Updated forward flags: {n} rows")
    else:
        # Dry-run: count how many would be affected
        count_sql = f"""
        SELECT 
            SUM(CASE WHEN ({_alias_case}) IN ({ft_systems}) THEN 1 ELSE 0 END) as forward_test_only_count,
            SUM(CASE WHEN rp.source_system IN ({fv_systems}) THEN 1 ELSE 0 END) as forward_validated_count
        FROM at_pick_outcomes_v2 po
        INNER JOIN trading_picks_v2 rp ON po.pick_id = rp.id
        WHERE po.forward_test_only = 0 OR po.forward_validated = 0
        """
        cursor.execute(count_sql)
        result = cursor.fetchone()
        ft_count = result['forward_test_only_count'] or 0
        fv_count = result['forward_validated_count'] or 0
        print(f"  [DRY-RUN] forward_test_only would be set for {ft_count} rows (source systems: {len(FORWARD_TEST_SOURCE_SYSTEMS)})")
        print(f"  [DRY-RUN] forward_validated would be set for {fv_count} rows (source systems: {len(FORWARD_VALIDATED_SOURCE_SYSTEMS)})")


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------
def print_stats(cursor, dry_run):
    if dry_run:
        # Show pre-build stats from source tables
        print("\n" + "=" * 60)
        print("SOURCE TABLE STATS (dry-run)")
        print("=" * 60)
        cursor.execute("SELECT COUNT(*) as c FROM at_raw_picks")
        print(f"at_raw_picks total: {cursor.fetchone()['c']:,}")
        cursor.execute("SELECT COUNT(*) as c FROM at_pick_outcomes")
        print(f"at_pick_outcomes total: {cursor.fetchone()['c']:,}")

        cursor.execute("""
            SELECT source_system, COUNT(*) as c
            FROM at_raw_picks
            GROUP BY source_system
            ORDER BY c DESC
            LIMIT 10
        """)
        print("\nTop sources in at_raw_picks:")
        for r in cursor.fetchall():
            print(f"  {r['source_system']}: {r['c']:,}")
        return

    print("\n" + "=" * 60)
    print("TRADING_PICKS_V2 SUMMARY")
    print("=" * 60)
    cursor.execute("SELECT COUNT(*) as c FROM trading_picks_v2")
    total = cursor.fetchone()["c"]
    print(f"Total rows: {total:,}")

    cursor.execute("""
        SELECT clean_status, COUNT(*) as c
        FROM trading_picks_v2
        GROUP BY clean_status
        ORDER BY c DESC
    """)
    for r in cursor.fetchall():
        pct = r["c"] / total * 100 if total else 0
        print(f"  {r['clean_status']}: {r['c']:,} ({pct:.1f}%)")

    cursor.execute("""
        SELECT COUNT(DISTINCT dedup_group_id) as c
        FROM trading_picks_v2
        WHERE dedup_group_id IS NOT NULL
    """)
    print(f"Duplicate groups: {cursor.fetchone()['c']:,}")

    print("\n" + "=" * 60)
    print("SOURCE DISTRIBUTION: v2 (CLEAN only) vs original")
    print("=" * 60)
    cursor.execute("""
        SELECT
            a.source_system,
            COUNT(*) as orig,
            SUM(CASE WHEN b.clean_status = 'CLEAN' THEN 1 ELSE 0 END) as clean
        FROM at_raw_picks a
        LEFT JOIN trading_picks_v2 b ON a.id = b.id
        GROUP BY a.source_system
        HAVING orig > 100
        ORDER BY orig DESC
    """)
    for r in cursor.fetchall():
        keep = r["clean"] or 0
        print(f"  {r['source_system']}: {r['orig']:,} → {keep:,} CLEAN")

    print("\n" + "=" * 60)
    print("AT_PICK_OUTCOMES_V2 SUMMARY")
    print("=" * 60)
    cursor.execute("SELECT COUNT(*) as c FROM at_pick_outcomes_v2")
    v2 = cursor.fetchone()["c"]
    cursor.execute("SELECT COUNT(*) as c FROM at_pick_outcomes")
    orig = cursor.fetchone()["c"]
    print(f"Original: {orig:,}")
    print(f"v2:       {v2:,}")
    print(f"Removed:  {orig - v2:,} ({(orig - v2) / orig * 100:.1f}%)")

    cursor.execute("""
        SELECT status, COUNT(*) as c
        FROM at_pick_outcomes_v2
        GROUP BY status
        ORDER BY c DESC
    """)
    print("\nStatus distribution:")
    for r in cursor.fetchall():
        print(f"  {r['status']}: {r['c']:,}")

    cursor.execute("""
        SELECT resolver_version, COUNT(*) as c
        FROM at_pick_outcomes_v2
        GROUP BY resolver_version
        ORDER BY c DESC
        LIMIT 6
    """)
    print("\nTop resolver_versions:")
    for r in cursor.fetchall():
        print(f"  {r['resolver_version']}: {r['c']:,}")

    print("\n" + "=" * 60)
    print("WIN RATE BY ASSET CLASS (v2)")
    print("=" * 60)
    cursor.execute("""
        SELECT
            asset_class,
            COUNT(*) as total,
            SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END) as wins,
            SUM(CASE WHEN status = 'LOST' THEN 1 ELSE 0 END) as losses,
            ROUND(
                SUM(CASE WHEN status = 'WON' THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN status IN ('WON','LOST') THEN 1 ELSE 0 END), 0)
                * 100, 2
            ) as wr
        FROM at_pick_outcomes_v2
        GROUP BY asset_class
        ORDER BY total DESC
    """)
    for r in cursor.fetchall():
        wr = f"{r['wr']}%" if r["wr"] is not None else "N/A"
        print(
            f"  {r['asset_class']}: {r['total']:,} picks, "
            f"{r['wins'] or 0}W/{r['losses'] or 0}L, WR={wr}"
        )

    # Duplicate audit
    print("\n" + "=" * 60)
    print("DUPLICATE AUDIT")
    print("=" * 60)
    cursor.execute("""
        SELECT COUNT(*) as c FROM at_raw_picks
    """)
    raw_total = cursor.fetchone()["c"]
    cursor.execute("""
        SELECT COUNT(*) as c FROM trading_picks_v2 WHERE clean_status = 'DUPLICATE'
    """)
    dup_count = cursor.fetchone()["c"]
    print(f"Duplicates removed: {dup_count:,} / {raw_total:,} ({dup_count/raw_total*100:.1f}%)")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Build clean ledger v2")
    parser.add_argument("--execute", action="store_true", help="Apply changes to the database")
    args = parser.parse_args()

    dry_run = not args.execute
    mode = "DRY-RUN" if dry_run else "EXECUTE"
    print("=" * 60)
    print(f"build_clean_ledger_v2.py — {mode} MODE")
    if dry_run:
        print("No changes will be made. Use --execute to apply.")
    print("=" * 60)

    # Use autocommit so flaky remote connections don't lose large txns.
    conn = None
    try:
        conn = get_conn(autocommit=not dry_run)
        with conn.cursor() as cursor:
            # trading_picks_v2
            print("\n--- trading_picks_v2 ---")
            create_trading_picks_v2(cursor, dry_run)
            populate_trading_picks_v2(cursor, dry_run)
            mark_banned_source(cursor, dry_run)
            mark_backfill_corrupt(cursor, dry_run)
            mark_split_affected(cursor, dry_run)
            mark_stale_resolved(cursor, dry_run)
            mark_duplicates(cursor, dry_run)

            # at_pick_outcomes_v2
            print("\n--- at_pick_outcomes_v2 ---")
            create_pick_outcomes_v2(cursor, dry_run)
            populate_pick_outcomes_v2(cursor, dry_run)
            populate_forward_flags(cursor, dry_run)

            # stats
            print_stats(cursor, dry_run)

        if dry_run:
            print("\nDry-run complete. No changes committed.")
        else:
            print("\nDone.")
    except Exception as e:  # noqa: BLE001 - annotate, then fail exactly as before
        print(f"\nERROR: {e}", file=sys.stderr)
        # The annotation is what the Actions UI shows; the traceback stays in
        # the log for the full stack.
        print(failure_annotation(e))
        raise
    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()
