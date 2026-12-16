#!/usr/bin/env python3
"""
Register catalog strategies and DNA permutations into the DNA Factory (factory_strategies table).

This ensures that when generate_picks.py runs with --tier-filter, it can find tier assignments
for all strategies including:
- Catalog strategies (from unified_strategy_catalog.json)
- Evolved/permutation strategies (from DNAPermutationEngine generation)
- Phoenix revival candidates
- Any strategy referenced by strategy_id in the registry

Usage:
    python tools/register_catalog_in_factory.py [--catalog PATH] [--output PATH] [--stats]
"""
import sys
import json
import hashlib
import sqlite3
import logging
import argparse
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional

# Ensure project root on path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("RegisterCatalogInFactory")

# DNA Factory DB
DB_PATH = PROJECT_ROOT / "battleground" / "data" / "dna_factory.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# Catalog path
DEFAULT_CATALOG = PROJECT_ROOT / "genome" / "data" / "unified_strategy_catalog.json"


def _strategy_id(name: str, symbol: str = "", timeframe: str = "") -> str:
    """Generate a deterministic MD5-based strategy ID (matches dna_strategy_factory.py)."""
    raw = f"{name}|{symbol}|{timeframe}"
    return hashlib.md5(raw.encode()).hexdigest()


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    """Create tables if they don't exist (mirrors dna_strategy_factory.py)."""
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS factory_strategies (
            strategy_id   TEXT PRIMARY KEY,
            name          TEXT,
            category      TEXT,
            combination_logic TEXT,
            components    TEXT,
            symbol        TEXT,
            timeframe     TEXT,
            genes         TEXT,
            tier          TEXT DEFAULT 'INCUBATOR',
            forward_trades   INTEGER DEFAULT 0,
            forward_wins     INTEGER DEFAULT 0,
            forward_losses   INTEGER DEFAULT 0,
            forward_wr       REAL DEFAULT 0,
            forward_sharpe   REAL DEFAULT 0,
            forward_pnl      REAL DEFAULT 0,
            expected_wr      REAL DEFAULT 0,
            expected_sharpe  REAL DEFAULT 0,
            created_at       TEXT,
            last_evaluated   TEXT,
            last_promoted    TEXT,
            last_signal      TEXT
        );

        CREATE TABLE IF NOT EXISTS factory_trades (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            strategy_id   TEXT,
            symbol        TEXT,
            direction     TEXT,
            entry_price   REAL,
            tp_price      REAL,
            sl_price      REAL,
            entry_time    TEXT,
            exit_time     TEXT,
            status        TEXT DEFAULT 'ACTIVE',
            exit_price    REAL,
            pnl_pct       REAL,
            created_at    TEXT,
            FOREIGN KEY (strategy_id) REFERENCES factory_strategies(strategy_id)
        );
    """)
    conn.commit()
    conn.close()
    logger.info("Database initialized at %s", DB_PATH)


def load_catalog(catalog_path: Path) -> List[Dict[str, Any]]:
    """Load strategies from unified_strategy_catalog.json."""
    try:
        with open(catalog_path, 'r') as f:
            catalog = json.load(f)
        strategies = catalog.get('strategies', [])
        logger.info("Loaded %d strategies from catalog: %s", len(strategies), catalog_path)
        return strategies
    except Exception as e:
        logger.error("Failed to load catalog: %s", e)
        return []


def register_catalog_strategies(catalog_strategies: List[Dict[str, Any]]) -> List[str]:
    """Register catalog strategies into factory_strategies. Idempotent.

    Uses the same strategy_id convention as generate_picks.py: the 'name' field
    directly (no MD5 hashing) since catalog strategies don't have an 'id' field.
    """
    conn = _get_conn()
    now = datetime.now(timezone.utc).isoformat()
    registered: List[str] = []

    for strat in catalog_strategies:
        # Use 'name' directly as strategy_id (matches generate_picks.py line 89)
        strategy_id = strat.get('name')
        if not strategy_id:
            continue

        # Build genes dict (exclude metadata fields)
        genes = {
            k: v for k, v in strat.items()
            if k not in ('id', 'name', 'symbol_specialization')
        }

        # Use symbol_specialization if present
        symbol = strat.get('symbol_specialization', '')
        timeframe = genes.get('timeframe', '4h')

        # Expected metrics from catalog if present
        expected_wr = strat.get('expected_wr', 0)
        expected_sharpe = strat.get('expected_sharpe', 0)

        conn.execute("""
            INSERT OR IGNORE INTO factory_strategies
                (strategy_id, name, category, combination_logic, components,
                 symbol, timeframe, genes, expected_wr, expected_sharpe, created_at)
            VALUES (?, ?, 'catalog', 'single', '[]', ?, ?, ?, ?, ?, ?)
        """, (
            strategy_id,  # Use name directly, no hashing
            strategy_id,
            symbol,
            timeframe,
            json.dumps(genes),
            expected_wr,
            expected_sharpe,
            now,
        ))
        registered.append(strategy_id)

    conn.commit()
    conn.close()
    logger.info("Registered %d catalog strategies", len(registered))
    return registered


def register_permutation_strategies() -> List[str]:
    """Register DNA permutation engine strategies by simulating generation.

    This registers all combinations that generate_permutations() could produce,
    so their tier is available when generate_picks.py runs with --tier-filter.
    """
    from genome import DNAPermutationEngine, StrategyDNA, CombinationLogic

    conn = _get_conn()
    now = datetime.now(timezone.utc).isoformat()
    registered: List[str] = []

    # Load catalog strategies to know what permutations could be generated
    catalog_strategies = load_catalog(DEFAULT_CATALOG)
    if not catalog_strategies:
        logger.warning("No catalog strategies to permute")
        return []

    # Convert to StrategyDNA objects
    dna_strategies = []
    for strat in catalog_strategies:
        strategy_id = strat.get('id') or strat.get('name')
        if not strategy_id:
            continue
        name = strat.get('name', strategy_id)
        genes = {k: v for k, v in strat.items() if k not in ('id', 'name', 'symbol_specialization')}
        dna = StrategyDNA(
            strategy_id=strategy_id,
            name=name,
            genes=genes,
            symbol_specialization=strat.get('symbol_specialization'),
            generation=0
        )
        dna_strategies.append(dna)

    # Generate permutations (mirrors generate_permutations in generate_picks.py)
    engine = DNAPermutationEngine()
    MAX_PERMUTATION_INPUT = 30
    if len(dna_strategies) > MAX_PERMUTATION_INPUT:
        dna_strategies = dna_strategies[:MAX_PERMUTATION_INPUT]

    if len(dna_strategies) >= 2:
        combos = engine.generate_all_permutations(
            dna_strategies,
            max_combo_size=3,
            logic_types=[
                CombinationLogic.WEIGHTED,
                CombinationLogic.MAJORITY,
                CombinationLogic.AND
            ]
        )
        for combo in combos:
            # combo.strategy_id is already 'combo_<md5>' — use directly, no double-hashing
            conn.execute("""
                INSERT OR IGNORE INTO factory_strategies
                    (strategy_id, name, category, combination_logic, components,
                     symbol, timeframe, genes, expected_wr, expected_sharpe, created_at)
                VALUES (?, ?, 'permutation', ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                combo.strategy_id,
                combo.name,
                combo.genes.get('combination_logic', 'WEIGHTED'),
                json.dumps(combo.genes.get('component_strategies', [])),
                combo.symbol_specialization or '',
                combo.genes.get('timeframe', '4h'),
                json.dumps(combo.genes),
                0,  # expected_wr - unknown until backtested
                0,  # expected_sharpe - unknown until backtested
                now,
            ))
            registered.append(combo.strategy_id)

    conn.commit()
    conn.close()
    logger.info("Registered %d permutation strategies", len(registered))
    return registered


def register_all() -> Dict[str, List[str]]:
    """Register both catalog and permutation strategies."""
    init_db()
    catalog = load_catalog(DEFAULT_CATALOG)
    catalog_registered = register_catalog_strategies(catalog)
    permutation_registered = register_permutation_strategies()
    return {
        'catalog': catalog_registered,
        'permutation': permutation_registered
    }


def print_stats() -> None:
    """Print factory stats."""
    conn = _get_conn()
    rows = conn.execute("SELECT * FROM factory_strategies").fetchall()
    conn.close()

    strategies = [dict(r) for r in rows]
    cats = [s for s in strategies if s['category'] == 'catalog']
    perms = [s for s in strategies if s['category'] == 'permutation']
    combos = [s for s in strategies if s['category'] == 'combo']
    expansions = [s for s in strategies if s['category'] == 'expansion']

    print("=" * 60)
    print("  DNA Factory Registry — Catalog & Permutation Registration")
    print("=" * 60)
    print(f"  Total strategies : {len(strategies)}")
    print(f"  Catalog          : {len(cats)}")
    print(f"  Permutations     : {len(perms)}")
    print(f"  Combos (factory) : {len(combos)}")
    print(f"  Expansions       : {len(expansions)}")
    print()

    # Tier distribution
    tier_counts: Dict[str, int] = {}
    for s in strategies:
        t = s.get('tier', 'INCUBATOR')
        tier_counts[t] = tier_counts.get(t, 0) + 1
    print("  TIER DISTRIBUTION:")
    for tier, cnt in sorted(tier_counts.items()):
        print(f"    {tier:<15s}  {cnt}")
    print("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(description="Register catalog + permutation strategies into DNA Factory")
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG,
                        help="Path to unified_strategy_catalog.json")
    parser.add_argument("--stats", action="store_true", help="Print registry stats")
    parser.add_argument("--register", action="store_true", help="Register strategies")
    args = parser.parse_args()

    if args.register or not args.stats:  # Default: register if no flags
        result = register_all()
        print(f"Catalog registered: {len(result['catalog'])}")
        print(f"Permutations registered: {len(result['permutation'])}")

    if args.stats:
        print_stats()


if __name__ == "__main__":
    main()