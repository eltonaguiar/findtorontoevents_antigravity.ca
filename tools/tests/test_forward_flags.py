#!/usr/bin/env python3
"""
test_forward_flags.py
=====================
Unit tests for forward_test_only / forward_validated flag logic in build_clean_ledger_v2.py

Semantic rule (per task spec):
- forward_test_only = 1 for picks whose source_system is a live shadow/paper origin
- forward_validated = 1 for picks with strategy-level ledger evidence (forward_validated=True in source), NOT based on resolution_method
"""

import pytest
from unittest.mock import patch, MagicMock
import sys
import os

# Add repo root to path
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO_ROOT)

from tools.build_clean_ledger_v2 import (
    FORWARD_TEST_SOURCE_SYSTEMS as LEDGER_FORWARD_TEST_SOURCE_SYSTEMS,
    SOURCE_SYSTEM_ALIASES as LEDGER_SOURCE_SYSTEM_ALIASES,
    create_pick_outcomes_v2,
    populate_forward_flags,
    populate_pick_outcomes_v2,
    get_conn,
    run_sql,
)

# ──────────────────────────────────────────────────────────────────────────────
# Forward flag source system classification
# ──────────────────────────────────────────────────────────────────────────────

# Live shadow/paper origin source systems (forward_test_only = 1)
FORWARD_TEST_SOURCE_SYSTEMS = {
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
    "fx_cot_extremes",
    "proven_edge",
    "prediction_market_consensus",
    "forex_copy_trader",
    "ml_strategy_reviver",  # if forward testing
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
}

# Input alias -> canonical label (mirrors SOURCE_SYSTEM_ALIASES in
# build_clean_ledger_v2.py): accepted on read, never emitted in the tuple.
SOURCE_SYSTEM_ALIASES = {
    "forward_signals": "incubator_fwd",
}


def _canonical(source_system):
    return SOURCE_SYSTEM_ALIASES.get(source_system, source_system)

# Source systems with strategy-level ledger evidence (forward_validated = 1)
FORWARD_VALIDATED_SOURCE_SYSTEMS = {
    "copy_trader_intel",  # 29 forward_validated in closed picks
    # Others could be added if they show forward_validated in source data
}

# Banned sources (excluded from CLEAN)
BANNED_SOURCES = {"Predictions", "sandbox_opposite", "rapid_fire", "incubator_gainer"}


class TestForwardFlagLogic:
    """Test forward flag population logic."""

    def test_forward_test_only_source_systems_defined(self):
        """Verify FORWARD_TEST_SOURCE_SYSTEMS matches observed data."""
        # From closed_picks.json: source systems with forward_test_only=True
        observed_forward_test = {
            "prediction_market_agents", "multi_asset_copytrader", "multi_asset_cot",
            "cta_replicator", "futures_tsmom_winner", "forex_copy_trader",
            "commodity_cross_momentum_winner", "etf_risk_parity",
            "fx_overnight_reversal", "fx_cot_extremes", "fx_carry_vix_regime",
            "etf_vix_term_structure", "bond_tlt_trend_vol_scaled"
        }
        # All observed must be in our classification
        assert observed_forward_test.issubset(FORWARD_TEST_SOURCE_SYSTEMS), \
            f"Missing observed forward_test source systems: {observed_forward_test - FORWARD_TEST_SOURCE_SYSTEMS}"

    def test_forward_validated_source_systems_defined(self):
        """Verify FORWARD_VALIDATED_SOURCE_SYSTEMS matches observed data."""
        # From closed_picks.json: source systems with forward_validated=True
        observed_forward_validated = {"copy_trader_intel"}
        assert observed_forward_validated.issubset(FORWARD_VALIDATED_SOURCE_SYSTEMS), \
            f"Missing observed forward_validated source systems: {observed_forward_validated - FORWARD_VALIDATED_SOURCE_SYSTEMS}"

    def test_no_overlap_between_forward_test_and_validated(self):
        """Ensure no source system is both forward_test_only and forward_validated by default."""
        # A source system could technically be both, but typically:
        # - forward_test_only = live/paper origin (real-time tracking)
        # - forward_validated = has historical ledger evidence
        # They represent different concepts
        intersection = FORWARD_TEST_SOURCE_SYSTEMS & FORWARD_VALIDATED_SOURCE_SYSTEMS
        # This is informational, not an assertion failure
        if intersection:
            print(f"Note: Source systems in both sets: {intersection}")

    def test_unverified_suspect_systems_removed(self):
        """PR #2472 + follow-up: dna_* aliases removed; forward label single.

        Removed (alias cleanup): genome mutation files reach the ledger as
        genome_mutations (integrator relabel), which stays. alpha_engine
        stays (positive emitter evidence).
        Single canonical label (was KEPT-both in #2472): forward_signals and
        incubator_fwd labelled the same live forward-paper file/scanner
        (ledger rows under both names, 435 / 964 at 2026-12-19 read). Now
        incubator_fwd is the sole tuple entry; forward_signals survives
        only as an input alias (DB-table/file name) mapping to it, so
        legacy-labelled rows keep the forward flag.
        """
        removed = {
            "dna_winner_picks", "dna_rapid_fire_mutations",
            "dna_confluence_mutations", "signal_engine_mutations",
        }
        assert removed.isdisjoint(FORWARD_TEST_SOURCE_SYSTEMS)
        assert "genome_mutations" in FORWARD_TEST_SOURCE_SYSTEMS
        assert "alpha_engine" in FORWARD_TEST_SOURCE_SYSTEMS
        assert "forward_signals" not in FORWARD_TEST_SOURCE_SYSTEMS
        assert "incubator_fwd" in FORWARD_TEST_SOURCE_SYSTEMS
        assert SOURCE_SYSTEM_ALIASES["forward_signals"] == "incubator_fwd"
        assert _canonical("forward_signals") in FORWARD_TEST_SOURCE_SYSTEMS

    def test_ledger_module_single_canonical_label(self):
        """The ledger tuple emits one label; forward_signals is input alias only."""
        assert "incubator_fwd" in LEDGER_FORWARD_TEST_SOURCE_SYSTEMS
        assert "forward_signals" not in LEDGER_FORWARD_TEST_SOURCE_SYSTEMS
        assert LEDGER_SOURCE_SYSTEM_ALIASES == {"forward_signals": "incubator_fwd"}
        assert set(FORWARD_TEST_SOURCE_SYSTEMS) == set(LEDGER_FORWARD_TEST_SOURCE_SYSTEMS)
        assert SOURCE_SYSTEM_ALIASES == LEDGER_SOURCE_SYSTEM_ALIASES

    def test_populate_forward_flags_normalises_alias_in_sql(self, capsys):
        """populate_forward_flags SQL maps forward_signals -> incubator_fwd."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {
            "forward_test_only_count": 1399, "forward_validated_count": 0,
        }
        populate_forward_flags(mock_cursor, dry_run=True)
        out = capsys.readouterr().out
        # run_sql truncates the dry-run preview at 180 chars, so assert on the
        # SQL actually handed to the cursor (the count query is untruncated).
        count_sql = mock_cursor.execute.call_args[0][0]
        assert "WHEN 'forward_signals' THEN 'incubator_fwd'" in count_sql
        assert "'incubator_fwd'" in count_sql
        assert "forward_test_only would be set for 1399 rows" in out

    def test_banned_sources_not_in_forward_sets(self):
        """Banned sources should not be classified as forward."""
        assert BANNED_SOURCES.isdisjoint(FORWARD_TEST_SOURCE_SYSTEMS)
        assert BANNED_SOURCES.isdisjoint(FORWARD_VALIDATED_SOURCE_SYSTEMS)


class TestForwardFlagsInBuildCleanLedger:
    """Integration tests for forward flag population in build_clean_ledger_v2."""

    @pytest.fixture
    def mock_cursor(self):
        """Create a mock cursor for testing SQL generation."""
        cursor = MagicMock()
        cursor.fetchall.return_value = []
        cursor.fetchone.return_value = {"c": 0}
        cursor.rowcount = 0
        return cursor

    @patch('tools.build_clean_ledger_v2.get_conn')
    def test_create_pick_outcomes_v2_includes_forward_columns(self, mock_get_conn, mock_cursor):
        """Verify CREATE TABLE includes forward_test_only and forward_validated columns."""
        mock_get_conn.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

        from tools.build_clean_ledger_v2 import create_pick_outcomes_v2
        import inspect
        create_pick_outcomes_v2(mock_cursor, dry_run=True)
        
        # The actual test is that the CREATE string in the function contains the columns
        source = inspect.getsource(create_pick_outcomes_v2)
        assert 'forward_test_only' in source, "forward_test_only column missing"
        assert 'forward_validated' in source, "forward_validated column missing"

    @patch('tools.build_clean_ledger_v2.get_conn')
    def test_populate_pick_outcomes_v2_includes_forward_columns(self, mock_get_conn, mock_cursor, capsys):
        """Verify INSERT includes forward_test_only and forward_validated columns."""
        mock_get_conn.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value = mock_cursor

        populate_pick_outcomes_v2(mock_cursor, dry_run=True)
        captured = capsys.readouterr()

        # Verify the INSERT was printed in dry-run
        assert 'INSERT' in captured.out, "INSERT not in output"
        assert 'at_pick_outcomes_v2' in captured.out, "at_pick_outcomes_v2 not in output"
        assert 'forward_test_only' in captured.out, "forward_test_only in INSERT missing"
        assert 'forward_validated' in captured.out, "forward_validated in INSERT missing"

    def test_forward_flag_population_logic_dry_run(self):
        """Test the forward flag logic that would be implemented."""
        # This is a logic test for the proposed implementation
        # The actual implementation will add CASE statements to set flags based on source_system

        # Sample test data
        test_cases = [
            # (source_system, expected_forward_test_only, expected_forward_validated)
            ("prediction_market_agents", 1, 0),
            ("multi_asset_copytrader", 1, 0),
            ("copy_trader_intel", 0, 1),  # Has ledger evidence
            ("rapid_fire", 0, 0),  # Banned
            ("incubator_gainer", 0, 0),  # Banned
            ("QuanEngine", 0, 0),  # Regular backtest
            ("proven_edge", 1, 0),  # Forward test
            ("regime_terminal", 1, 0),  # Forward test
            ("feature_signals", 1, 0),  # Forward test
            ("incubator_fwd", 1, 0),  # Canonical forward label
            ("forward_signals", 1, 0),  # Alias -> incubator_fwd (canonicalised)
            ("UNKNOWN", 0, 0),
        ]

        for source_sys, exp_ft, exp_fv in test_cases:
            ft = 1 if _canonical(source_sys) in FORWARD_TEST_SOURCE_SYSTEMS else 0
            fv = 1 if source_sys in FORWARD_VALIDATED_SOURCE_SYSTEMS else 0
            assert ft == exp_ft, f"{source_sys}: forward_test_only expected {exp_ft}, got {ft}"
            assert fv == exp_fv, f"{source_sys}: forward_validated expected {exp_fv}, got {fv}"

    def test_dry_run_prints_impact_counts(self):
        """Test that dry-run mode would print impact counts for forward flags."""
        # This validates the expected output format
        # The actual implementation should print something like:
        # [DRY-RUN] forward_test_only would be set for X rows (source systems: ...)
        # [DRY-RUN] forward_validated would be set for Y rows (source systems: ...)
        expected_output_elements = [
            "forward_test_only",
            "forward_validated",
            "would be set",
        ]
        # This is a placeholder - actual test runs the script


# ---------------------------------------------------------------------------
# Regression: Clean Ledger v2 Rebuild 2013 Lost connection (2026-12-22)
# ---------------------------------------------------------------------------
class TestFuzzyDeletePlanAndLostConnectionRetry:
    """The fuzzy README-linked DELETE must not rely on missing InnoDB stats.

    Root cause (reproduced locally 2026-12-22): at_pick_outcomes_v2 is
    DROP+CREATE'd each run, so it has no statistics. The optimizer then drove
    the fuzzy DELETE from the 20k-row TEMPORARY table _dirty_keys and probed
    at_pick_outcomes_v2 by its single-column `strategy` index, taking 60-90 s
    and letting the remote connection die. The next statement (the forward
    flags UPDATE) failed with pymysql 2013. ANALYZE TABLE + STRAIGHT_JOIN make
    the DELETE run in ~0.1 s.
    """

    def test_fuzzy_delete_analyzes_table_and_pins_join_order(self):
        executed = []

        class RecordingCursor:
            rowcount = 0
            def execute(self, sql, *args):
                executed.append(" ".join(sql.split()))

        populate_pick_outcomes_v2(RecordingCursor(), dry_run=False)

        # ANALYZE TABLE must be executed before the fuzzy DELETE.
        analyze_idx = next(i for i, s in enumerate(executed)
                            if s.startswith("ANALYZE TABLE at_pick_outcomes_v2"))
        delete_idx = next(i for i, s in enumerate(executed)
                           if s.startswith("DELETE po FROM at_pick_outcomes_v2 po")
                           and "_dirty_keys" in s)
        assert analyze_idx < delete_idx
        # The fuzzy DELETE must pin at_pick_outcomes_v2 as the driving table
        # instead of an INNER JOIN whose order depends on fresh stats.
        fuzzy = executed[delete_idx]
        assert "STRAIGHT_JOIN _dirty_keys dk" in fuzzy
        assert "INNER JOIN _dirty_keys" not in fuzzy

    def test_run_sql_retries_lost_connection_2013(self):
        import pymysql

        class FlakyCursor:
            def __init__(self):
                self.calls = 0
                self.rowcount = 7
                self.connection = MagicMock()

            def execute(self, sql):
                self.calls += 1
                if self.calls == 1:
                    raise pymysql.err.OperationalError(
                        2013, "Lost connection to MySQL server during query")

        cur = FlakyCursor()
        assert run_sql(cur, "SELECT 1", dry_run=False, label="test") == 7
        assert cur.calls == 2
        cur.connection.ping.assert_called_once_with(reconnect=True)

    def test_run_sql_does_not_retry_sql_errors(self):
        import pymysql

        class BadCursor:
            def __init__(self):
                self.calls = 0
                self.rowcount = 0
                self.connection = MagicMock()

            def execute(self, sql):
                self.calls += 1
                raise pymysql.err.OperationalError(1054, "Unknown column")

        cur = BadCursor()
        with pytest.raises(pymysql.err.OperationalError):
            run_sql(cur, "SELECT bad", dry_run=False, label="test")
        assert cur.calls == 1
        cur.connection.ping.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])