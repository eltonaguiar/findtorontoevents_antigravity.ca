#!/usr/bin/env python3
"""Tests for the single-owner active_picks.json store.

Run: python3 tests/test_active_picks_store.py
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.active_picks_store import (  # noqa: E402
    DEFAULT_OWNER,
    apply_caps,
    audit,
    dedupe,
    infer_owner,
    merge_write,
    pick_identity,
)


def make_pick(symbol="BTCUSDT", strategy="s1", source="alpha_engine",
              direction="LONG", entry=100.0, **extra):
    row = {
        "symbol": symbol,
        "strategy": strategy,
        "source_system": source,
        "direction": direction,
        "entry_price": entry,
        "confidence": 0.5,
    }
    row.update(extra)
    return row


class TestOwnership(unittest.TestCase):
    def test_explicit_owner_wins(self):
        self.assertEqual(infer_owner({"_owner": "x", "source_system": "copy_trader_okx"}), "x")

    def test_copy_trader_rows_are_not_alpha_engine(self):
        for src in ("copy_trader_intel", "copy_trader_okx", "copy_trader_hyperliquid"):
            self.assertEqual(infer_owner({"source_system": src}), "copy_trader_intel", src)

    def test_clone_strategy_prefix_attributed_to_copy_trader(self):
        self.assertEqual(
            infer_owner({"source_system": "other", "strategy": "clone_hl_copy_ABC_41M"}),
            "copy_trader_intel",
        )

    def test_unattributed_row_belongs_to_alpha_engine(self):
        self.assertEqual(infer_owner({"source_system": "binance_smart_money"}), DEFAULT_OWNER)
        self.assertEqual(infer_owner({}), DEFAULT_OWNER)

    def test_non_dict_is_alpha_engine(self):
        self.assertEqual(infer_owner("garbage"), DEFAULT_OWNER)


class TestIdentity(unittest.TestCase):
    def test_same_identity_for_reexact_emission(self):
        a = make_pick()
        b = make_pick(confidence=0.9)
        self.assertEqual(pick_identity(a), pick_identity(b))

    def test_two_strategies_on_one_symbol_are_distinct(self):
        """Regression: run 47605579234 collapsed 163 picks to 38 by symbol alone."""
        a = make_pick(strategy="copy_hl_NMTD_25M")
        b = make_pick(strategy="stocks_rsi2_pullback")
        self.assertNotEqual(pick_identity(a), pick_identity(b))

    def test_opposite_direction_is_distinct(self):
        self.assertNotEqual(
            pick_identity(make_pick(direction="LONG")),
            pick_identity(make_pick(direction="SHORT")),
        )

    def test_dedupe_collapses_exact_duplicates_only(self):
        rows = [make_pick(), make_pick(confidence=0.7), make_pick(strategy="s2")]
        out, removed = dedupe(rows)
        self.assertEqual(len(out), 2)
        self.assertEqual(removed, 1)
        # last occurrence wins
        self.assertEqual(out[0]["confidence"], 0.7)


class TestMergeWrite(unittest.TestCase):
    def setUp(self):
        # The store now consults the audit3 denylist. These fixtures must not
        # depend on the checked-in ledger (BTCUSDT LONG is a killed symbol).
        self._deny_prev = os.environ.get("AUDIT3_DENYLIST_DISABLED")
        os.environ["AUDIT3_DENYLIST_DISABLED"] = "1"
        self.tmp = tempfile.mkdtemp()
        self.path = Path(self.tmp) / "active_picks.json"

    def tearDown(self):
        if self._deny_prev is None:
            os.environ.pop("AUDIT3_DENYLIST_DISABLED", None)
        else:
            os.environ["AUDIT3_DENYLIST_DISABLED"] = self._deny_prev

    def _seed(self, rows):
        self.path.write_text(json.dumps(rows), encoding="utf-8")

    def test_preserves_other_owners_rows(self):
        self._seed([make_pick(symbol="ETHUSDT", strategy="ct_a",
                              source="copy_trader_intel")])
        merge_write(owner="alpha_engine", incoming=[make_pick(symbol="BTCUSDT")],
                    path=self.path)
        rows = json.loads(self.path.read_text())
        owners = {infer_owner(r) for r in rows}
        self.assertIn("copy_trader_intel", owners)
        self.assertIn("alpha_engine", owners)
        self.assertEqual(len(rows), 2)

    def test_replaces_only_own_rows(self):
        self._seed([
            make_pick(symbol="BTCUSDT", strategy="old_ae"),
            make_pick(symbol="ETHUSDT", strategy="ct_a", source="copy_trader_intel"),
        ])
        merge_write(owner="alpha_engine",
                    incoming=[make_pick(symbol="SOLUSDT", strategy="new_ae")],
                    path=self.path)
        rows = json.loads(self.path.read_text())
        strategies = {r["strategy"] for r in rows}
        self.assertNotIn("old_ae", strategies)   # owner's old row replaced
        self.assertIn("ct_a", strategies)        # foreign row preserved
        self.assertIn("new_ae", strategies)

    def test_merge_does_not_lose_distinct_strategies(self):
        """The 163 -> 38 regression, end to end."""
        incoming = [make_pick(symbol="BTCUSDT", strategy=f"strat_{i}") for i in range(10)]
        self._seed([])
        merge_write(owner="alpha_engine", incoming=incoming, path=self.path,
                    apply_caps_enabled=False)
        rows = json.loads(self.path.read_text())
        self.assertEqual(len(rows), 10)

    def test_caps_do_not_delete_foreign_rows(self):
        foreign = [make_pick(symbol="BTCUSDT", strategy=f"ct_{i}",
                             source="copy_trader_intel") for i in range(5)]
        self._seed(foreign)
        merge_write(owner="alpha_engine",
                    incoming=[make_pick(symbol="BTCUSDT", strategy="ae_1")],
                    path=self.path)
        rows = json.loads(self.path.read_text())
        self.assertEqual(sum(1 for r in rows if infer_owner(r) == "copy_trader_intel"), 5)

    def test_caps_limit_own_rows_per_symbol(self):
        incoming = [make_pick(symbol="BTCUSDT", strategy=f"ae_{i}") for i in range(5)]
        self._seed([])
        merge_write(owner="alpha_engine", incoming=incoming, path=self.path)
        rows = json.loads(self.path.read_text())
        self.assertLessEqual(len(rows), 2)

    def test_dry_run_does_not_write(self):
        self._seed([make_pick(strategy="keep")])
        before = self.path.read_text()
        stats = merge_write(owner="alpha_engine",
                            incoming=[make_pick(symbol="SOLUSDT")],
                            path=self.path, dry_run=True)
        self.assertEqual(self.path.read_text(), before)
        self.assertTrue(stats["dry_run"])
        self.assertEqual(stats["written"], 0)

    def test_written_file_is_valid_json_and_rows_tagged(self):
        self._seed([])
        merge_write(owner="alpha_engine", incoming=[make_pick()], path=self.path)
        rows = json.loads(self.path.read_text())
        self.assertEqual(rows[0]["_owner"], "alpha_engine")

    def test_backup_written(self):
        self._seed([make_pick()])
        merge_write(owner="alpha_engine", incoming=[make_pick(symbol="XRPUSDT")],
                    path=self.path)
        self.assertTrue(self.path.with_suffix(".json.bak").exists())

    def test_expired_foreign_row_is_dropped(self):
        stale = make_pick(symbol="OLDUSDT", strategy="ct_old",
                          source="copy_trader_intel")
        stale["created_at"] = "2020-01-01T00:00:00+00:00"
        stale["asset_class"] = "CRYPTO"
        self._seed([stale, make_pick(symbol="ETHUSDT", strategy="ct_new",
                                     source="copy_trader_intel")])
        merge_write(owner="alpha_engine", incoming=[make_pick(symbol="BTCUSDT")],
                    path=self.path)
        rows = json.loads(self.path.read_text())
        symbols = {r["symbol"] for r in rows}
        self.assertNotIn("OLDUSDT", symbols)
        self.assertIn("ETHUSDT", symbols)

    def test_fresh_foreign_row_survives_prune(self):
        fresh = make_pick(symbol="ETHUSDT", strategy="ct_new",
                          source="copy_trader_intel")
        fresh["created_at"] = "2099-01-01T00:00:00+00:00"
        self._seed([fresh])
        merge_write(owner="alpha_engine", incoming=[make_pick(symbol="BTCUSDT")],
                    path=self.path)
        self.assertIn("ETHUSDT", {r["symbol"] for r in json.loads(self.path.read_text())})
        self.assertIn("ETHUSDT", {r["symbol"] for r in json.loads(self.path.read_text())})

    def test_empty_incoming_clears_only_own_slice(self):
        """An owner's empty refresh empties its slice, never anyone else's."""
        self._seed([
            make_pick(strategy="ct", source="copy_trader_intel"),
            make_pick(symbol="ETHUSDT", strategy="ae", source="alpha_engine"),
        ])
        stats = merge_write(owner="copy_trader_intel", incoming=[], path=self.path)
        rows = json.loads(self.path.read_text())
        self.assertEqual(stats["total_rows"], 1)
        self.assertEqual(rows[0]["strategy"], "ae")

    def test_handles_corrupt_file_without_raising(self):
        self.path.write_text("{not json", encoding="utf-8")
        stats = merge_write(owner="alpha_engine", incoming=[make_pick()], path=self.path)
        self.assertEqual(stats["total_rows"], 1)


class TestCaps(unittest.TestCase):
    def test_conflict_drops_minority_direction(self):
        rows = [make_pick(direction="LONG", strategy="a"),
                make_pick(direction="LONG", strategy="b"),
                make_pick(direction="SHORT", strategy="c")]
        out, stats = apply_caps(rows, "alpha_engine", max_per_symbol=2, max_picks=100)
        self.assertEqual(stats["direction_conflict_drops"], 1)
        self.assertEqual(len(out), 2)


class TestAudit(unittest.TestCase):
    def test_audit_reports_duplicate_ids(self):
        tmp = tempfile.mkdtemp()
        path = Path(tmp) / "active_picks.json"
        path.write_text(json.dumps([
            make_pick(id="dup::1"), make_pick(id="dup::1"),
            make_pick(symbol="ETHUSDT", strategy="other"),
        ]), encoding="utf-8")
        report = audit(path)
        self.assertEqual(report["rows"], 3)
        self.assertTrue(report["duplicate_identities"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
