#!/usr/bin/env python3
"""The DB funnel must not insert a NEW open pick from a killed audit3 cell,
but must keep syncing terminal rows so outcomes still resolve.

Run: python3 tests/test_mysql_sync_audit3_gate.py
"""

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.mysql_trading_sync import audit3_filter  # noqa: E402

ENV_KEYS = ("AUDIT3_DENYLIST_LEDGER", "AUDIT3_DENYLIST_HIT_LOG", "AUDIT3_DENYLIST_DISABLED")

KILL_CELL = {
    "asset_class": "FOREX", "strategy": "killed_strat", "direction": "LONG",
    "verdict": "KILL", "n": 25, "pf": 0.04, "net_expectancy_pct": -0.8,
}


def pick(status="OPEN", strategy="killed_strat", direction="LONG"):
    return {
        "symbol": "EURUSD=X", "strategy": strategy, "direction": direction,
        "asset_class": "FOREX", "status": status, "entry_price": 1.1,
    }


class Audit3FilterTest(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        os.environ["AUDIT3_DENYLIST_LEDGER"] = str(d / "ledger.json")
        os.environ["AUDIT3_DENYLIST_HIT_LOG"] = str(d / "hits.jsonl")
        os.environ.pop("AUDIT3_DENYLIST_DISABLED", None)
        (d / "ledger.json").write_text(json.dumps({
            "schema": "audit3.test",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": {}, "cells": [KILL_CELL], "symbols": [],
            "kill_tribunal": {"kills": []},
        }), encoding="utf-8")

    def tearDown(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_open_pick_in_killed_cell_is_denied(self):
        self.assertIn("audit3 KILL", audit3_filter(pick()))

    def test_terminal_rows_are_never_filtered(self):
        for status in ("TP_HIT", "SL_HIT", "LOST", "TIME_EXIT", "EXPIRED", "CLOSED"):
            self.assertIsNone(audit3_filter(pick(status=status)), status)

    def test_clean_pick_passes(self):
        self.assertIsNone(audit3_filter(pick(strategy="clean_strat", direction="SHORT")))

    def test_kill_switch_disables(self):
        os.environ["AUDIT3_DENYLIST_DISABLED"] = "1"
        self.assertIsNone(audit3_filter(pick()))

    def test_missing_ledger_fails_open(self):
        os.environ["AUDIT3_DENYLIST_LEDGER"] = str(Path(self.tmp.name) / "nope.json")
        self.assertIsNone(audit3_filter(pick()))


if __name__ == "__main__":
    unittest.main()
