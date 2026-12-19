#!/usr/bin/env python3
"""The active_picks store must not persist a pick the audit3 tribunal killed.

The kill tribunal is only real if every write path consults it; the store is
the choke point every producer goes through. These tests pin the gate's
contract: direct kills bind, the class gate keeps its paper exemption, and a
missing/stale ledger fails open instead of halting every emitter.

Run: python3 tests/test_active_picks_store_denylist_gate.py
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.active_picks_store import merge_write  # noqa: E402

ENV_KEYS = ("AUDIT3_DENYLIST_LEDGER", "AUDIT3_DENYLIST_HIT_LOG", "AUDIT3_DENYLIST_DISABLED")

KILL_CELL = {
    "asset_class": "FOREX", "strategy": "killed_strat", "direction": "LONG",
    "verdict": "KILL", "n": 25, "pf": 0.04, "net_expectancy_pct": -0.8,
}
CLASS_KILL = {
    "scope": "class", "asset_class": "FOREX", "verdict": "KILL",
    "n": 259, "pf": 0.43, "net_expectancy_pct": -0.25,
}


def make_pick(symbol="EURUSD=X", strategy="clean_strat", direction="LONG", **extra):
    row = {
        "symbol": symbol,
        "strategy": strategy,
        "source_system": "unit_test",
        "direction": direction,
        "entry_price": 1.1,
        "asset_class": "FOREX",
    }
    row.update(extra)
    return row


class DenylistGateTest(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.ledger = self.dir / "audit3_ledger.json"
        self.hits = self.dir / "hits.jsonl"
        self.book = self.dir / "active_picks.json"
        os.environ["AUDIT3_DENYLIST_LEDGER"] = str(self.ledger)
        os.environ["AUDIT3_DENYLIST_HIT_LOG"] = str(self.hits)
        os.environ.pop("AUDIT3_DENYLIST_DISABLED", None)

    def tearDown(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def write_ledger(self, *, cells=(), classes=(), age_days=0.0):
        generated = (datetime.now(timezone.utc) - timedelta(days=age_days)).isoformat()
        ledger = {
            "schema": "audit3.test",
            "generated_at": generated,
            "summary": {},
            "cells": list(cells),
            "symbols": [],
            "kill_tribunal": {"kills": list(classes)},
        }
        self.ledger.write_text(json.dumps(ledger), encoding="utf-8")

    def test_kill_cell_is_not_persisted_and_is_logged(self):
        self.write_ledger(cells=[KILL_CELL])
        stats = merge_write(owner="unit_test",
                            incoming=[make_pick(strategy="killed_strat")],
                            path=self.book)
        self.assertEqual(stats["denied_by_audit3"], 1)
        self.assertEqual(stats["written"], 0)
        self.assertEqual(stats["denied_by_audit3_detail"][0]["strategy"], "killed_strat")
        self.assertTrue(self.hits.exists())
        entry = json.loads(self.hits.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(entry["strategy"], "killed_strat")
        self.assertIn("audit3 KILL", entry["reason"])

    def test_clean_pick_passes(self):
        self.write_ledger(cells=[KILL_CELL])
        stats = merge_write(owner="unit_test", incoming=[make_pick()], path=self.book)
        self.assertEqual(stats["denied_by_audit3"], 0)
        self.assertEqual(stats["written"], 1)

    def test_missing_ledger_fails_open(self):
        stats = merge_write(owner="unit_test",
                            incoming=[make_pick(strategy="killed_strat")],
                            path=self.book)
        self.assertEqual(stats["denied_by_audit3"], 0)
        self.assertEqual(stats["written"], 1)

    def test_stale_ledger_fails_open(self):
        self.write_ledger(cells=[KILL_CELL], age_days=30)
        stats = merge_write(owner="unit_test",
                            incoming=[make_pick(strategy="killed_strat")],
                            path=self.book)
        self.assertEqual(stats["denied_by_audit3"], 0)
        self.assertEqual(stats["written"], 1)

    def test_kill_switch_disables_gate(self):
        self.write_ledger(cells=[KILL_CELL])
        os.environ["AUDIT3_DENYLIST_DISABLED"] = "1"
        stats = merge_write(owner="unit_test",
                            incoming=[make_pick(strategy="killed_strat")],
                            path=self.book)
        self.assertEqual(stats["denied_by_audit3"], 0)
        self.assertEqual(stats["written"], 1)

    def test_class_kill_blocks_non_paper_but_exempts_paper(self):
        self.write_ledger(classes=[CLASS_KILL])
        blocked = merge_write(owner="unit_test", incoming=[make_pick()], path=self.book)
        self.assertEqual(blocked["denied_by_audit3"], 1)
        paper = merge_write(owner="unit_test",
                            incoming=[make_pick(strategy="paper_strat", paper_only=True)],
                            path=self.book)
        self.assertEqual(paper["denied_by_audit3"], 0)
        self.assertEqual(paper["written"], 1)


if __name__ == "__main__":
    unittest.main()
