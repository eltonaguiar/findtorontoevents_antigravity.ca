"""
Tests for tier-gated pick emission in genome.generate_picks

Uses sys.modules mocking to prevent heavy genome imports (pandas etc.)
"""

import sys
import types
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Mock the heavy genome package only while exec_module runs.
# MUST be ModuleType, not MagicMock: MagicMock.__getattr__ raises AttributeError
# on __spec__ and pytest collection of later `from genome.X import ...` dies.
# Leaving a stub with __path__=[] in sys.modules makes genome a fake empty package
# → ModuleNotFoundError for genome.mega_mutation_live_tracker (CI #2153).
_genome_mock = types.ModuleType("genome")
_genome_mock.DNAPermutationEngine = MagicMock
_genome_mock.DNABacktester = MagicMock
_genome_mock.StrategyRegistry = MagicMock
_genome_mock.StrategyDNA = MagicMock
_genome_mock.create_strategy_dna = MagicMock()
_genome_mock.CombinationLogic = MagicMock()
_genome_mock.MarketRegime = MagicMock()

_spec = importlib.util.spec_from_file_location(
    "genome.generate_picks",
    Path(__file__).resolve().parent.parent / "genome" / "generate_picks.py",
)
_mod = importlib.util.module_from_spec(_spec)
with patch.dict(
    sys.modules,
    {"genome": _genome_mock, "genome.generate_picks": _mod},
):
    _spec.loader.exec_module(_mod)

should_emit_pick = _mod.should_emit_pick


# ------------------------------------------------------------------ #
#  should_emit_pick tests
# ------------------------------------------------------------------ #

def test_incubator_not_emitted():
    assert should_emit_pick("INCUBATOR") is False


def test_sandbox_emitted():
    assert should_emit_pick("SANDBOX") is True


def test_fresh_picks_emitted():
    assert should_emit_pick("FRESH_PICKS") is True


def test_dna_master_emitted():
    assert should_emit_pick("DNA_MASTER") is True


def test_unknown_tier_not_emitted_in_strict_mode():
    assert should_emit_pick(None, strict=True) is False
    assert should_emit_pick("UNKNOWN", strict=True) is False


def test_unknown_tier_emitted_by_default():
    """UNKNOWN is not a tier verdict: catalog ids are not in the factory
    registry at all (#2292/#2394), so the default gate must not read UNKNOWN
    as INCUBATOR. --tier-strict keeps the original semantics."""
    assert should_emit_pick("UNKNOWN") is True
    assert should_emit_pick(None) is True


def test_incubator_not_emitted_in_either_mode():
    assert should_emit_pick("INCUBATOR") is False
    assert should_emit_pick("INCUBATOR", strict=True) is False
