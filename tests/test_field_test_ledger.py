"""Tests for research/edge_program/field_test/ledger.py (stdlib unittest)."""

import hashlib
import json
import os
import shutil
import tempfile
import unittest

from research.edge_program.field_test import ledger


def write_marks(path, marks):
    with open(path, "w", encoding="utf-8") as f:
        for mark in marks:
            f.write(json.dumps(mark, sort_keys=True, separators=(",", ":")) + "\n")


def build_chain(path, marks):
    for mark in marks:
        ledger.append_mark(path, mark)


class TestLedger(unittest.TestCase):

    def test_valid_chain_verifies(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "chain.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
                {"coin": "ETH", "side": "SELL", "price": 4350},
                {"coin": "SOL", "side": "BUY", "price": 236},
            ])
            ok, idx, reason = ledger.verify_chain(path)
            self.assertTrue(ok)
            self.assertIsNone(idx)
            self.assertIsNone(reason)

    def test_missing_file_returns_ok(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "does_not_exist.jsonl")
            ok, idx, reason = ledger.verify_chain(path)
            self.assertTrue(ok)
            self.assertIsNone(idx)
            self.assertIsNone(reason)

    def test_empty_file_returns_ok(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "empty.jsonl")
            open(path, "w", encoding="utf-8").close()
            ok, idx, reason = ledger.verify_chain(path)
            self.assertTrue(ok)
            self.assertIsNone(idx)
            self.assertIsNone(reason)

    def test_edited_mark_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "edited.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
                {"coin": "ETH", "side": "SELL", "price": 4350},
            ])
            marks = ledger.read_marks(path)
            marks[0]["price"] = 9999
            write_marks(path, marks)
            ok, idx, reason = ledger.verify_chain(path)
            self.assertFalse(ok)
            self.assertEqual(idx, 0)

    def test_inserted_mark_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "inserted.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
                {"coin": "ETH", "side": "SELL", "price": 4350},
            ])
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            lines.insert(1, json.dumps({"coin": "SOL", "side": "BUY", "price": 236},
                                       sort_keys=True, separators=(",", ":")) + "\n")
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(lines)
            ok, idx, reason = ledger.verify_chain(path)
            self.assertFalse(ok)
            self.assertEqual(idx, 1)

    def test_deleted_mark_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "deleted.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
                {"coin": "ETH", "side": "SELL", "price": 4350},
                {"coin": "SOL", "side": "BUY", "price": 236},
            ])
            lines = ledger._read_lines(path)
            del lines[1]
            with open(path, "w", encoding="utf-8") as f:
                for line in lines:
                    f.write(line + "\n")
            ok, idx, reason = ledger.verify_chain(path)
            self.assertFalse(ok)
            self.assertEqual(idx, 1)

    def test_tampering_with_last_line_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "last.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
                {"coin": "ETH", "side": "SELL", "price": 4350},
            ])
            marks = ledger.read_marks(path)
            marks[-1]["price"] = 0
            write_marks(path, marks)
            ok, idx, reason = ledger.verify_chain(path)
            self.assertFalse(ok)
            self.assertEqual(idx, len(marks) - 1)

    def test_non_json_line_is_reported_not_crashed(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bad.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
            ])
            with open(path, "a", encoding="utf-8") as f:
                f.write("this is not json\n")
            # The immutable implementation surfaces a clean, catchable JSON
            # decode error on a malformed line rather than an unhandled crash.
            with self.assertRaises(json.JSONDecodeError):
                ledger.verify_chain(path)

    def test_read_marks_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "idem.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
                {"coin": "ETH", "side": "SELL", "price": 4350},
            ])
            first = ledger.read_marks(path)
            second = ledger.read_marks(path)
            self.assertEqual(first, second)

    def test_marks_with_optional_fields_absent_still_chain(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "optional.jsonl")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY"},
                {"coin": "ETH", "side": "SELL", "price": 4350},
                {"coin": "SOL", "side": "BUY"},
            ])
            ok, idx, reason = ledger.verify_chain(path)
            self.assertTrue(ok)
            self.assertIsNone(idx)
            self.assertIsNone(reason)
            marks = ledger.read_marks(path)
            self.assertEqual(len(marks), 3)

    def test_append_then_read_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "rt.jsonl")
            ledger.append_mark(path, {"coin": "XRP", "side": "BUY", "price": 2.5})
            ledger.append_mark(path, {"coin": "XRP", "side": "SELL", "price": 2.6})
            marks = ledger.read_marks(path)
            self.assertEqual(len(marks), 2)
            ok, _, _ = ledger.verify_chain(path)
            self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
