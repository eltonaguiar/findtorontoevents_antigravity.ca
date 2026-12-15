"""The class gate must not accept a sample size as an excuse (2026-12-15).

Before this fix the gate blocked a class only at n>=100. ETF (n=75, WR 6.7%,
PF 0.080) and BOND (n=43, WR 7.0%, PF 0.293) stayed under it and supplied 19 of
the 23 live STRONG_BUY labels on /audit's picks-now board.
"""
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tools.asset_class_canon import canonical_class  # noqa: E402
from tools.picks_now_intrabar_gate import (  # noqa: E402
    apply_class_fail_gate,
    class_fail_reason,
)

TRUTH = {
    "CRYPTO": {"n": 4004, "wr_pct": 36.1, "pf": 1.028, "verdict": "FAIL"},
    "FOREX": {"n": 712, "wr_pct": 30.5, "pf": 0.627, "verdict": "FAIL"},
    "ETF": {"n": 75, "wr_pct": 6.7, "pf": 0.08, "verdict": "INSUFFICIENT_N"},
    "BOND": {"n": 43, "wr_pct": 7.0, "pf": 0.293, "verdict": "INSUFFICIENT_N"},
    "FUTURES": {"n": 103, "wr_pct": 42.7, "pf": 1.333, "verdict": "FAIL"},
    "SMALL": {"n": 12, "wr_pct": 5.0, "pf": 0.1, "verdict": "INSUFFICIENT_N"},
}


class TestSubHundredClassGate(unittest.TestCase):
    def test_etf_below_hundred_cannot_supply_strong_buy(self):
        d, note = apply_class_fail_gate("STRONG_BUY", "ETF", TRUTH, "DVY", "STRONG_BUY")
        self.assertEqual(d, "WATCH")
        self.assertIn("below_bar", note)

    def test_bond_below_hundred_cannot_supply_strong_buy(self):
        d, note = apply_class_fail_gate("STRONG_BUY", "BOND", TRUTH, "PZA", "STRONG_BUY")
        self.assertEqual(d, "WATCH")
        self.assertIn("below_bar", note)

    def test_measured_fail_still_blocks(self):
        d, note = apply_class_fail_gate("STRONG_BUY", "FOREX", TRUTH, "EURUSD=X", "STRONG_BUY")
        self.assertEqual(d, "WATCH")
        self.assertIn("FAIL", note)

    def test_futures_fails_even_though_win_rate_is_above_floor(self):
        # WR 42.7% clears the 40% floor, but the verdict is FAIL.
        d, note = apply_class_fail_gate("STRONG_BUY", "FUTURES", TRUTH, "ES=F", "STRONG_BUY")
        self.assertEqual(d, "WATCH")
        self.assertIn("FAIL", note)

    def test_tiny_sample_is_not_judged(self):
        # 12 rows is below the floor: no label is changed, no reason is invented.
        self.assertIsNone(class_fail_reason("SMALL", TRUTH))
        d, note = apply_class_fail_gate("STRONG_BUY", "SMALL", TRUTH, "X", "STRONG_BUY")
        self.assertEqual(d, "STRONG_BUY")
        self.assertEqual(note, "")

    def test_short_labels_are_untouched(self):
        d, note = apply_class_fail_gate("WATCH", "ETF", TRUTH, "DVY", "WATCH")
        self.assertEqual(d, "WATCH")
        self.assertEqual(note, "")

    def test_probation_sleeve_is_exempt(self):
        d, note = apply_class_fail_gate("STRONG_BUY", "CRYPTO", TRUTH, "BTCUSDT", "SHORT")
        self.assertEqual(d, "STRONG_BUY")
        self.assertIn("probation", note)

    def test_unknown_class_is_untouched(self):
        d, note = apply_class_fail_gate("STRONG_BUY", "NOT_A_CLASS", TRUTH, "ZZZ", "STRONG_BUY")
        self.assertEqual(d, "STRONG_BUY")
        self.assertEqual(note, "")


class TestCanonicalLabels(unittest.TestCase):
    def test_meme_aliases(self):
        for label in ("MEME", "meme", "memecoin", "MEME_COIN"):
            self.assertEqual(canonical_class(label), "MEMECOIN")

    def test_penny_aliases(self):
        for label in ("PENNY", "PENNYSTOCK", "PENNY_STOCK", "CHEAP_STOCK"):
            self.assertEqual(canonical_class(label), "PENNY_STOCK")

    def test_equity_aliases(self):
        self.assertEqual(canonical_class("STOCKS"), "EQUITY")

    def test_unknown_passes_through(self):
        self.assertEqual(canonical_class("OPTIONS"), "OPTIONS")
        self.assertEqual(canonical_class(None), "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
