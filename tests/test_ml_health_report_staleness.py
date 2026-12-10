#!/usr/bin/env python3
"""Pins two defects measured in alpha_engine/ml_health_monitor.py on 2026-12-10.

1. feature_health_report.json writes `alive_features`, but check_feature_health only read
   `features_online` / `active_features` - so features_online was ALWAYS 0. The on-disk
   report said alive_features=2 and the monitor published 0, hence coverage_pct 0.0.
2. The on-disk report was generated 2026-05-27 (197 days old, 5 picks) and the monitor
   published action='halt' as if it described the current pipeline. Staleness is now
   reported instead of assumed away.
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "alpha_engine"))
import ml_health_monitor as m


def _iso(days_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()


class FeatureHealthReportTests(unittest.TestCase):
    def setUp(self):
        self._orig = m.FEATURE_HEALTH_PATH
        self.addCleanup(lambda: setattr(m, "FEATURE_HEALTH_PATH", self._orig))

    def _point_at(self, payload):
        d = tempfile.mkdtemp()
        p = Path(d) / "feature_health_report.json"
        p.write_text(json.dumps(payload), encoding="utf-8")
        m.FEATURE_HEALTH_PATH = p

    def test_alive_features_is_read_as_features_online(self):
        self._point_at({"generated_at": _iso(0), "health_score": 0.95,
                        "alive_features": 30, "total_features": 32})
        r = m.check_feature_health()
        self.assertEqual(r["features_online"], 30,
                         "the report field is alive_features; reading only features_online made this 0")
        self.assertAlmostEqual(r["coverage_pct"], 30 / 32, places=6)

    def test_fresh_healthy_report_is_ok(self):
        self._point_at({"generated_at": _iso(0), "health_score": 0.95,
                        "alive_features": 32, "total_features": 32})
        r = m.check_feature_health()
        self.assertEqual(r["action"], "ok")
        self.assertTrue(r["ml_trading_ok"])
        self.assertFalse(r["report_stale"])

    def test_old_report_is_flagged_stale_and_halts(self):
        self._point_at({"generated_at": _iso(200), "health_score": 0.95,
                        "alive_features": 32, "total_features": 32})
        r = m.check_feature_health()
        self.assertTrue(r["report_stale"], "a 200-day-old report must be flagged stale")
        self.assertGreater(r["report_age_days"], m.MAX_REPORT_AGE_DAYS)
        self.assertEqual(r["action"], "halt", "an unrefreshable report must not enable ML trading")
        self.assertFalse(r["ml_trading_ok"])
        self.assertIn("days old", r["reason"])

    def test_stale_report_reason_names_the_age_not_just_the_score(self):
        self._point_at({"generated_at": _iso(197), "health_score": 0.0625,
                        "alive_features": 2, "total_features": 32})
        r = m.check_feature_health()
        self.assertIn("197", r["reason"])
        self.assertEqual(r["features_online"], 2)
        self.assertEqual(r["features_total"], 32)

    def test_missing_report_still_halts(self):
        m.FEATURE_HEALTH_PATH = Path(tempfile.mkdtemp()) / "does_not_exist.json"
        r = m.check_feature_health()
        self.assertEqual(r["action"], "halt")
        self.assertFalse(r["ml_trading_ok"])

    def test_unparseable_generated_at_does_not_crash_or_fake_freshness(self):
        self._point_at({"generated_at": "not-a-date", "health_score": 0.95,
                        "alive_features": 32, "total_features": 32})
        r = m.check_feature_health()
        self.assertIsNone(r["report_age_days"])
        self.assertFalse(r["report_stale"])
        self.assertEqual(r["action"], "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
