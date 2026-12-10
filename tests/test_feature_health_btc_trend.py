#!/usr/bin/env python3
"""Regression test for UnboundLocalError('btc_trend') in feature_health._extract_ml_features.

Measured on main 2026-12-10, in the log of alpha-engine-live run 48593673333:

    [FEATURE HEALTH] Report failed (non-fatal): cannot access local variable 'btc_trend'
    where it is not associated with a value

Consequence: generate_health_report() aborted every cycle, feature_health_report.json stayed
frozen at 2026-05-27, and ml_health_monitor republished that stale report as current pipeline
health (action="halt"), so ML trading never re-enabled.

The bug: btc_trend was assigned inside the BUY/LONG branch only, then used in the SELL/SHORT
branch. Any SHORT pick raised, and the whole report aborted with it.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "alpha_engine"))
import feature_health as fh


class BtcTrendUnboundTests(unittest.TestCase):
    def test_short_pick_does_not_raise(self):
        # No ml_features_at_entry -> the reconstructing path, which is where btc_trend was unbound.
        out = fh._extract_ml_features({"direction": "SHORT", "entry_price": 100.0})
        self.assertIsInstance(out, dict)

    def test_short_pick_alignment_defaults_to_zero(self):
        out = fh._extract_ml_features({"direction": "SHORT", "entry_price": 100.0})
        self.assertAlmostEqual(out["direction_market_alignment"], 0.0)

    def test_long_pick_alignment_defaults_to_zero(self):
        out = fh._extract_ml_features({"direction": "LONG", "entry_price": 100.0})
        self.assertAlmostEqual(out["direction_market_alignment"], 0.0)

    def test_short_pick_still_reconstructs_other_features(self):
        out = fh._extract_ml_features({"direction": "SHORT", "entry_price": 100.0,
                                       "stop_loss": 95.0, "take_profit": 110.0})
        self.assertIn("direction_market_alignment", out)
        self.assertNotEqual(out.get("direction_market_alignment"), None)

    def test_embedded_ml_features_returned_verbatim(self):
        payload = {"btc_24h_change_norm": 0.42, "rsi_at_entry": 55.0}
        out = fh._extract_ml_features({"direction": "SHORT", "ml_features_at_entry": payload})
        self.assertEqual(out, payload, "an embedded ml_features_at_entry must be returned unchanged")

    def test_signal_type_alias_is_honoured(self):
        out = fh._extract_ml_features({"signal_type": "short", "entry_price": 100.0})
        self.assertAlmostEqual(out["direction_market_alignment"], 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
