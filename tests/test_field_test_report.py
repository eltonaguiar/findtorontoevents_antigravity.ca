import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import mean, stdev

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "edge_program" / "field_test"))

from report import analyze_ledger, analyze_slot, summary_table  # noqa: E402


def _write_ledger(marks):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
    try:
        for mark in marks:
            tmp.write(json.dumps(mark) + "\n")
        tmp.close()
        return tmp.name
    except BaseException:
        tmp.close()
        raise


class TestFieldTestReport(unittest.TestCase):
    def test_empty_ledger_returns_no_rows(self):
        path = _write_ledger([])
        try:
            self.assertEqual(analyze_ledger(path), [])
        finally:
            import os
            os.unlink(path)

    def test_single_slot_mean_stderr_and_ci(self):
        marks = [{"slot": "alpha", "pnl": v} for v in (0.1, 0.2, 0.3, 0.4)]
        path = _write_ledger(marks)
        try:
            rows = analyze_ledger(path)
        finally:
            import os
            os.unlink(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["slot"], "alpha")
        self.assertEqual(rows[0]["n"], 4)
        self.assertAlmostEqual(rows[0]["mean"], 0.25)
        expected_sem = stdev([0.1, 0.2, 0.3, 0.4]) / math.sqrt(4)
        self.assertAlmostEqual(rows[0]["stderr"], expected_sem)
        margin = 1.96 * expected_sem
        self.assertAlmostEqual(rows[0]["ci_lo"], 0.25 - margin)
        self.assertAlmostEqual(rows[0]["ci_hi"], 0.25 + margin)
        self.assertFalse(rows[0]["kill"])
        self.assertEqual(rows[0]["status"], "PASS")

    def test_multiple_slots_preserve_first_seen_order(self):
        marks = [
            {"slot": "beta", "pnl": 1.0},
            {"slot": "alpha", "pnl": 2.0},
            {"slot": "beta", "pnl": 3.0},
        ]
        path = _write_ledger(marks)
        try:
            rows = analyze_ledger(path)
        finally:
            import os
            os.unlink(path)
        self.assertEqual([r["slot"] for r in rows], ["beta", "alpha"])
        self.assertEqual(rows[0]["n"], 2)
        self.assertEqual(rows[1]["n"], 1)
        self.assertEqual(rows[1]["stderr"], 0.0)
        self.assertEqual(rows[1]["ci_lo"], rows[1]["ci_hi"])

    def test_missing_slot_key_grouped_under_none(self):
        marks = [
            {"pnl": 1.0},
            {"pnl": 2.0},
            {"slot": None, "pnl": 3.0},
        ]
        path = _write_ledger(marks)
        try:
            rows = analyze_ledger(path)
        finally:
            import os
            os.unlink(path)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["slot"])
        self.assertEqual(rows[0]["n"], 3)

    def test_kill_by_min_n(self):
        marks = [{"slot": "s", "pnl": 1.0} for _ in range(5)]
        path = _write_ledger(marks)
        try:
            row = analyze_ledger(path, thresholds={"min_n": 20})[0]
        finally:
            import os
            os.unlink(path)
        self.assertTrue(row["kill"])
        self.assertEqual(row["status"], "KILL")

    def test_kill_by_negative_mean(self):
        marks = [{"slot": "s", "pnl": v} for v in (-1.0, -2.0)]
        path = _write_ledger(marks)
        try:
            row = analyze_ledger(path, thresholds={"min_n": 1, "min_mean": 0.0})[0]
        finally:
            import os
            os.unlink(path)
        self.assertTrue(row["kill"])
        self.assertEqual(row["status"], "KILL")

    def test_pass_when_above_thresholds(self):
        marks = [{"slot": "s", "pnl": v} for v in (1.0, 2.0, 3.0)]
        path = _write_ledger(marks)
        try:
            row = analyze_ledger(path, thresholds={"min_n": 2, "min_mean": 0.0})[0]
        finally:
            import os
            os.unlink(path)
        self.assertFalse(row["kill"])
        self.assertEqual(row["status"], "PASS")

    def test_default_thresholds_never_kill(self):
        marks = [{"slot": "s", "pnl": -5.0}]
        path = _write_ledger(marks)
        try:
            row = analyze_ledger(path)[0]
        finally:
            import os
            os.unlink(path)
        self.assertFalse(row["kill"])

    def test_summary_table_formatting(self):
        rows = [
            analyze_slot("alpha", [{"pnl": 1.0}, {"pnl": 2.0}], thresholds={"min_n": 1}),
            analyze_slot("beta", [{"pnl": -1.0}], thresholds={"min_mean": 0.0}),
        ]
        table = summary_table(rows)
        self.assertIn("slot", table)
        self.assertIn("mean", table)
        self.assertIn("status", table)
        self.assertIn("alpha", table)
        self.assertIn("beta", table)
        self.assertIn("KILL", table)
        self.assertIn("PASS", table)
        lines = table.strip().split("\n")
        self.assertEqual(len(lines), 4)  # header, separator, two rows
        self.assertEqual(set(lines[1].replace(" ", "")), {"-"})


if __name__ == "__main__":
    unittest.main()
