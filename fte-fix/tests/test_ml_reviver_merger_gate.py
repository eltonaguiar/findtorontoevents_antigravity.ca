#!/usr/bin/env python3
"""Regression tests for the ML reviver merger safety gates.

The reviver is DISABLED (ML_REVIVER_ENABLED != 1) and returns [] without
writing ml_reviver_picks.json, yet the merger used to re-read the stale
committed file and merge July-dated picks into active_picks.json every 2h.
These tests pin:
  1. The merger does nothing while the reviver is DISABLED.
  2. Even when enabled, picks past expires_at / max hold are never merged.

Run: python3 -m pytest tests/test_ml_reviver_merger_gate.py -q
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import alpha_engine.ml_reviver_merger as merger  # noqa: E402
from alpha_engine.active_picks_store import merge_write as real_merge_write  # noqa: E402

# --- audit3 denylist isolation (2026-11-19 pattern, same as
# tests/test_feed_hygiene_additional_fixes.py) ---------------------------------
# These tests exercise the reviver age/expiry gate on synthetic CRYPTO fixtures.
# When the live audit3 ledger marks CRYPTO a KILL class, the class gate rejects
# them before the rule under test is reached. The denylist has its own tests in
# tests/test_audit3_enforcement.py; disable it here and restore on teardown.


def setUpModule():
    os.environ["AUDIT3_DENYLIST_DISABLED"] = "1"


def tearDownModule():
    os.environ.pop("AUDIT3_DENYLIST_DISABLED", None)


NOW = datetime.now(timezone.utc)


def _stale_july_pick(i=0):
    return {
        "id": f"ml_enhanced_STALE{i}USDT::2026-07-11",
        "strategy": f"ml_enhanced_STALE{i}USDT_15m_B_lightgbm",
        "symbol": f"STALE{i}USDT",
        "direction": "BUY",
        "entry_price": 100.0,
        "entry_date": "2026-07-11",
        "timestamp": "2026-07-11T03:54:49+00:00",
        "created_at": "2026-07-11T03:54:49+00:00",
        "expires_at": "2026-07-11T11:54:49+00:00",
        "status": "ACTIVE",
        "asset_class": "CRYPTO",
        "source_system": "ml_strategy_reviver",
    }


def _fresh_pick():
    return {
        "id": "ml_enhanced_FRESHUSDT::fresh",
        "strategy": "ml_enhanced_FRESHUSDT_1h_A_xgboost",
        "symbol": "FRESHUSDT",
        "direction": "BUY",
        "entry_price": 50.0,
        "entry_date": NOW.strftime("%Y-%m-%d"),
        "timestamp": NOW.isoformat(),
        "created_at": NOW.isoformat(),
        "expires_at": (NOW + timedelta(hours=12)).isoformat(),
        "status": "ACTIVE",
        "asset_class": "CRYPTO",
        "source_system": "ml_strategy_reviver",
    }


def _fresh_foreign_row():
    return {
        "id": "foreign::OTHERUSDT::fresh",
        "strategy": "some_other_strategy",
        "symbol": "OTHERUSDT",
        "direction": "BUY",
        "entry_price": 10.0,
        "timestamp": NOW.isoformat(),
        "created_at": NOW.isoformat(),
        "expires_at": (NOW + timedelta(hours=24)).isoformat(),
        "status": "ACTIVE",
        "asset_class": "CRYPTO",
        "source_system": "alpha_engine",
    }


class _MergeEnv:
    """Isolated tmp active_picks.json + ml_reviver_picks.json."""

    def __init__(self, incoming, active=None):
        self.tmp = Path(tempfile.mkdtemp())
        self.active_path = self.tmp / "active_picks.json"
        self.reviver_path = self.tmp / "ml_reviver_picks.json"
        self.active_path.write_text(json.dumps(active or []), encoding="utf-8")
        self.reviver_path.write_text(json.dumps(incoming), encoding="utf-8")

    def rows(self):
        return json.loads(self.active_path.read_text(encoding="utf-8"))


def _patched_merge(env):
    return mock.patch.object(
        merger,
        "merge_write",
        side_effect=lambda owner, incoming: real_merge_write(
            owner=owner, incoming=incoming, path=env.active_path,
        ),
    )


class TestMergerDisabledGate(unittest.TestCase):
    def test_disabled_merger_does_not_merge_stale_file(self):
        env = _MergeEnv([_stale_july_pick(0), _stale_july_pick(1)], [_fresh_foreign_row()])
        before = env.active_path.read_text(encoding="utf-8")
        with mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(merger, "REVIVER_PATH", env.reviver_path), \
                _patched_merge(env):
            os.environ.pop("ML_REVIVER_ENABLED", None)
            written = merger.merge_reviver_picks()
        self.assertEqual(written, 0)
        self.assertEqual(env.active_path.read_text(encoding="utf-8"), before)
        self.assertEqual(len(env.rows()), 1)

    def test_disabled_merger_does_not_merge_even_fresh_picks(self):
        env = _MergeEnv([_fresh_pick()], [_fresh_foreign_row()])
        with mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(merger, "REVIVER_PATH", env.reviver_path), \
                _patched_merge(env):
            os.environ.pop("ML_REVIVER_ENABLED", None)
            written = merger.merge_reviver_picks()
        self.assertEqual(written, 0)
        self.assertEqual(len(env.rows()), 1)


class TestMergerAgeExpiry(unittest.TestCase):
    def test_enabled_merger_drops_expired_picks(self):
        env = _MergeEnv(
            [_stale_july_pick(0), _stale_july_pick(1), _fresh_pick()],
            [_fresh_foreign_row()],
        )
        with mock.patch.dict(os.environ, {"ML_REVIVER_ENABLED": "1"}), \
                mock.patch.object(merger, "REVIVER_PATH", env.reviver_path), \
                _patched_merge(env):
            written = merger.merge_reviver_picks()
        strategies = {r.get("strategy") for r in env.rows()}
        self.assertEqual(written, 1)
        self.assertIn("ml_enhanced_FRESHUSDT_1h_A_xgboost", strategies)
        self.assertNotIn("ml_enhanced_STALE0USDT_15m_B_lightgbm", strategies)
        self.assertNotIn("ml_enhanced_STALE1USDT_15m_B_lightgbm", strategies)

    def test_enabled_merger_drops_pick_without_expires_at_but_old_created_at(self):
        old = _stale_july_pick(0)
        old.pop("expires_at", None)  # falls back to created_at + MAX_HOLD_HOURS
        env = _MergeEnv([old], [_fresh_foreign_row()])
        with mock.patch.dict(os.environ, {"ML_REVIVER_ENABLED": "1"}), \
                mock.patch.object(merger, "REVIVER_PATH", env.reviver_path), \
                _patched_merge(env):
            written = merger.merge_reviver_picks()
        self.assertEqual(written, 0)
        self.assertEqual(len(env.rows()), 1)


class TestReviverGate(unittest.TestCase):
    def test_is_reviver_enabled_defaults_off(self):
        from alpha_engine.ml_strategy_reviver import is_reviver_enabled
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ML_REVIVER_ENABLED", None)
            self.assertFalse(is_reviver_enabled())
        with mock.patch.dict(os.environ, {"ML_REVIVER_ENABLED": "1"}):
            self.assertTrue(is_reviver_enabled())


if __name__ == "__main__":
    unittest.main(verbosity=2)
