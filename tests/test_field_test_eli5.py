"""Tests for research/edge_program/field_test/eli5.py (stdlib unittest).

Covers: exactly 5 lines, labels present and in order, missing fields degrade
to 'unknown', with/without spec, numeric formatting, determinism, list values.
"""

import unittest

from research.edge_program.field_test.eli5 import (
    DEFAULT_KILL,
    LABELS,
    UNKNOWN,
    generate_eli5,
)


class TestGenerateEli5(unittest.TestCase):

    def test_returns_exactly_five_lines(self):
        out = generate_eli5({"what": "BTC BUY @ 115500"}, {"kill": "pf < 1.0"})
        self.assertEqual(len(out), 5)
        self.assertTrue(all(isinstance(line, str) for line in out))

    def test_labels_present_and_in_order(self):
        out = generate_eli5({}, {})
        self.assertEqual([line.split(": ", 1)[0] for line in out], list(LABELS))

    def test_prefix_format_is_label_colon_space(self):
        out = generate_eli5({}, {})
        for line in out:
            label, _, rest = line.partition(": ")
            self.assertIn(label, LABELS)
            self.assertTrue(rest)  # value is non-empty even when degraded

    def test_missing_fields_degrade_to_unknown(self):
        out = generate_eli5({}, None)
        self.assertEqual(out, [f"{label}: {UNKNOWN}" for label in LABELS])

    def test_none_mark_and_spec_do_not_raise(self):
        out = generate_eli5(None, None)
        self.assertEqual(len(out), 5)
        self.assertEqual(out, [f"{label}: {UNKNOWN}" for label in LABELS])

    def test_mark_values_used(self):
        mark = {
            "what": "BTC BUY @ 115500",
            "rule": "keltner_squeeze",
            "expect": "mean reversion",
            "wrong": "price keeps squeezing",
        }
        out = generate_eli5(mark, {})
        self.assertEqual(out[0], "WHAT: BTC BUY @ 115500")
        self.assertEqual(out[1], "RULE: keltner_squeeze")
        self.assertEqual(out[2], "EXPECT: mean reversion")
        self.assertEqual(out[3], "WRONG: price keeps squeezing")
        self.assertEqual(out[4], f"KILL: {DEFAULT_KILL}")

    def test_spec_fills_fields_missing_from_mark(self):
        spec = {
            "rule": "spec_rule_7",
            "expect": "pf > 1.2",
            "wrong": "pf <= 1.2",
            "kill": "pf < 1.0 over 20 trades",
        }
        out = generate_eli5({"what": "something happened"}, spec)
        self.assertEqual(out[1], "RULE: spec_rule_7")
        self.assertEqual(out[2], "EXPECT: pf > 1.2")
        self.assertEqual(out[3], "WRONG: pf <= 1.2")
        self.assertEqual(out[4], "KILL: pf < 1.0 over 20 trades")

    def test_mark_takes_precedence_over_spec(self):
        out = generate_eli5(
            {"rule": "mark_rule"},
            {"rule": "spec_rule", "kill": "spec_kill"},
        )
        self.assertEqual(out[1], "RULE: mark_rule")
        self.assertEqual(out[4], "KILL: spec_kill")

    def test_null_values_degrade_to_unknown(self):
        out = generate_eli5(
            {"what": None, "rule": None, "expect": None, "wrong": None},
            {"kill": None},
        )
        self.assertEqual(out, [f"{label}: {UNKNOWN}" for label in LABELS])

    def test_numeric_formatting(self):
        mark = {
            "what": 42,
            "rule": 3.5,
            "expect": 100.0,
            "wrong": 0,
        }
        spec = {"kill": 2.0}
        out = generate_eli5(mark, spec)
        self.assertEqual(out[0], "WHAT: 42")
        self.assertEqual(out[1], "RULE: 3.5")
        self.assertEqual(out[2], "EXPECT: 100")
        self.assertEqual(out[3], "WRONG: 0")
        self.assertEqual(out[4], "KILL: 2")

    def test_boolean_formatting(self):
        out = generate_eli5({"what": True, "rule": False}, {})
        self.assertEqual(out[0], "WHAT: true")
        self.assertEqual(out[1], "RULE: false")

    def test_list_values_are_joined(self):
        mark = {
            "rule": ["keltner_squeeze", "rsi2_filter"],
            "wrong": ["pnl < 0", "drawdown > 10%"],
        }
        out = generate_eli5(mark, {})
        self.assertEqual(out[1], "RULE: keltner_squeeze, rsi2_filter")
        self.assertEqual(out[3], "WRONG: pnl < 0, drawdown > 10%")

    def test_deterministic_same_input_twice(self):
        mark = {"what": "evt", "rule": "r", "expect": "e", "wrong": "w"}
        spec = {"kill": "k"}
        first = generate_eli5(mark, spec)
        second = generate_eli5(dict(mark), dict(spec))
        self.assertEqual(first, second)
        self.assertEqual(generate_eli5(mark, spec), first)

    def test_extra_mark_keys_do_not_affect_output(self):
        mark = {"what": "evt", "junk": {"nested": "dict"}, "extra": [1, 2, 3]}
        out = generate_eli5(mark, {})
        self.assertEqual(out[0], "WHAT: evt")
        self.assertEqual(out[1], f"RULE: {UNKNOWN}")


if __name__ == "__main__":
    unittest.main()
