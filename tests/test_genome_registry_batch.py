"""Tests for genome.strategy_registry batch auto-registration (2026-12-23).

genome-daily-pipeline registers 300,146 permutations in one
`strategy_registry.py --update-performance` call. The per-row
connect/commit path could not finish inside the 45-minute job timeout;
auto_register_strategies() now writes in one connection with periodic
commits and must give the same result as the single-row methods.
"""
import importlib.util
import sqlite3
import sys
from pathlib import Path

_genome_dir = Path(__file__).resolve().parent.parent / "genome"


def _load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, _genome_dir / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_dna_mod = _load_module("genome.dna_engine", "dna_engine.py")
_reg_mod = _load_module("genome.strategy_registry", "strategy_registry.py")

StrategyDNA = _dna_mod.StrategyDNA
StrategyRegistry = _reg_mod.StrategyRegistry


def _make_strategy(idx: int, parents=None) -> StrategyDNA:
    # each permutation must have a distinct (component_ids, logic) key: the
    # permutations table is UNIQUE(component_ids, combination_logic)
    if parents is None:
        parents = ("seed_a", f"seed_b_{idx}")
    return StrategyDNA(
        strategy_id=f"combo_{idx}",
        name=f"Combo {idx}",
        genes={"combination_logic": "and", "idx": idx},
        parent_strategies=list(parents),
        generation=1,
    )


def test_auto_register_batch_registers_all_and_skips_second_time(tmp_path):
    db = tmp_path / "registry.db"
    reg = StrategyRegistry(db_path=str(db))
    strategies = [_make_strategy(i) for i in range(25)]

    res = reg.auto_register_strategies(strategies)
    assert res == {"registered": 25, "updated": 0, "skipped": 0}

    conn = sqlite3.connect(str(db))
    try:
        assert conn.execute("SELECT COUNT(*) FROM strategies").fetchone()[0] == 25
        assert conn.execute("SELECT COUNT(*) FROM permutations").fetchone()[0] == 25
        assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 25
        row = conn.execute(
            "SELECT component_ids, combination_logic, status FROM permutations WHERE combo_id='combo_0'"
        ).fetchone()
    finally:
        conn.close()
    assert row == ('["seed_a", "seed_b_0"]', "and", "untested")

    # Second call skips everything and writes no duplicate rows
    res2 = reg.auto_register_strategies(strategies)
    assert res2 == {"registered": 0, "updated": 0, "skipped": 25}
    conn = sqlite3.connect(str(db))
    try:
        assert conn.execute("SELECT COUNT(*) FROM strategies").fetchone()[0] == 25
        assert conn.execute("SELECT COUNT(*) FROM permutations").fetchone()[0] == 25
    finally:
        conn.close()


def test_single_register_permutation_still_works(tmp_path):
    db = tmp_path / "registry.db"
    reg = StrategyRegistry(db_path=str(db))
    s = _make_strategy(1)

    assert reg.register_permutation(s) is True
    assert reg.register_permutation(s) is True  # idempotent update path

    conn = sqlite3.connect(str(db))
    try:
        assert conn.execute("SELECT COUNT(*) FROM permutations").fetchone()[0] == 1
    finally:
        conn.close()
