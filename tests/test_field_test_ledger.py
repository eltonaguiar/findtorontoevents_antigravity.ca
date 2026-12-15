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


def _append_many(path, who, n):
    for i in range(n):
        ledger.append_mark(path, {"who": who, "i": i})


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
            ok, idx, reason = ledger.verify_chain(path)
            self.assertFalse(ok)
            self.assertEqual(idx, 1)
            self.assertIn("malformed", reason)
            # readers skip the bad line instead of raising
            self.assertEqual(len(ledger.read_marks(path)), 1)

    def test_torn_last_line_does_not_raise(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "torn.jsonl")
            build_chain(path, [{"coin": "BTC", "side": "BUY", "price": 115500}])
            with open(path, "a", encoding="utf-8") as f:
                f.write('{"coin":"ETH","hash":')
            ok, idx, reason = ledger.verify_chain(path)
            self.assertFalse(ok)
            self.assertEqual(idx, 1)
            self.assertEqual(len(ledger.read_marks(path)), 1)

    def test_trailing_blank_line_does_not_break_append(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "blank.jsonl")
            build_chain(path, [{"coin": "BTC", "side": "BUY", "price": 115500}])
            with open(path, "a", encoding="utf-8") as f:
                f.write("\n\n")
            ledger.append_mark(path, {"coin": "ETH", "side": "SELL", "price": 4350})
            ok, idx, reason = ledger.verify_chain(path)
            self.assertTrue(ok, reason)

    def test_truncation_is_caught_by_anchor_not_chain(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "trunc.jsonl")
            anchor = os.path.join(d, "trunc.anchor")
            build_chain(path, [
                {"coin": "BTC", "side": "BUY", "price": 115500},
                {"coin": "ETH", "side": "SELL", "price": 4350},
                {"coin": "SOL", "side": "BUY", "price": 236},
            ])
            ledger.anchor_head(path, anchor)
            lines = ledger._read_lines(path)
            del lines[-1]
            with open(path, "w", encoding="utf-8") as f:
                for line in lines:
                    f.write(line + "\n")
            # the chain alone cannot see a deleted tail
            self.assertTrue(ledger.verify_chain(path)[0])
            ok, reason = ledger.verify_anchor(path, anchor)
            self.assertFalse(ok)
            self.assertIn("truncated", reason)

    def test_concurrent_appends_form_one_chain(self):
        import multiprocessing as mp
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "conc.jsonl")
            ctx = mp.get_context("fork")
            procs = [ctx.Process(target=_append_many, args=(path, who, 5))
                     for who in ("a", "b")]
            for p in procs:
                p.start()
            for p in procs:
                p.join(60)
            self.assertTrue(all(p.exitcode == 0 for p in procs))
            ok, idx, reason = ledger.verify_chain(path)
            self.assertTrue(ok, reason)
            self.assertEqual(len(ledger.read_marks(path)), 10)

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
