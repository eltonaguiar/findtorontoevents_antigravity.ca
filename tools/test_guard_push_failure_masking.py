#!/usr/bin/env python3
"""Unit tests for tools/guard_push_failure_masking.py.

Run: python3 tools/test_guard_push_failure_masking.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from guard_push_failure_masking import ALLOW_MARKER, scan_text  # noqa: E402

LOOP_NOFAIL = """
jobs:
  j:
    steps:
      - name: Commit
        run: |
          git commit -m "x [skip ci]"
          for i in 1 2 3; do
            bash .github/scripts/safe_push.sh && break
            echo "retry $i"
            sleep 5
          done
"""

LOOP_WITH_FLAG = """
jobs:
  j:
    steps:
      - name: Commit
        run: |
          pushed=false
          for i in 1 2 3; do
            if bash .github/scripts/safe_push.sh; then pushed=true; break; fi
          done
          if [ "$pushed" = false ]; then
            echo "::error::push failed"
            exit 1
          fi
"""

SWALLOW = """
jobs:
  j:
    steps:
      - name: Commit
        run: bash .github/scripts/safe_push.sh || echo "Push failed (non-fatal)"
"""

SWALLOW_BLOCK = """
jobs:
  j:
    steps:
      - name: Commit
        run: |
          bash .github/scripts/safe_push.sh || { echo "::error::push failed"; exit 1; }
"""

SURFACED = """
jobs:
  j:
    steps:
      - name: Commit
        run: bash .github/scripts/safe_push.sh || echo "::warning::data stale until the next push"
"""

SWALLOW_NEXT = """
jobs:
  j:
    steps:
      - name: Commit
        run: |
          bash .github/scripts/safe_commit_push.sh \\
            "chore: refresh [skip ci]" \\
            data.json \\
            || echo "not pushed"
"""

COE_SILENT = """
jobs:
  j:
    steps:
      - name: Commit
        continue-on-error: true
        run: bash .github/scripts/safe_push.sh
"""

COE_WARNED = """
jobs:
  j:
    steps:
      - name: Commit
        continue-on-error: true
        run: bash .github/scripts/safe_push.sh || echo "::warning::data stale"
"""

ALLOWED = f"""
jobs:
  j:
    steps:
      - name: Commit
        run: bash .github/scripts/safe_push.sh || true  # {ALLOW_MARKER} FTP still ships
"""


def kinds(text):
    return [v["kind"] for v in scan_text(text, "wf.yml")]


class GuardPushMaskingTests(unittest.TestCase):
    def test_loop_without_failure_is_flagged(self):
        self.assertEqual(kinds(LOOP_NOFAIL), ["LOOP_NOFAIL"])

    def test_loop_with_flag_and_exit_is_clean(self):
        self.assertEqual(kinds(LOOP_WITH_FLAG), [])

    def test_same_line_swallow_is_flagged(self):
        self.assertEqual(kinds(SWALLOW), ["SWALLOW"])

    def test_swallow_with_exit_is_clean(self):
        self.assertEqual(kinds(SWALLOW_BLOCK), [])

    def test_warning_is_not_a_silent_mask(self):
        self.assertEqual(kinds(SURFACED), [])

    def test_swallow_on_continuation_line_is_flagged(self):
        self.assertEqual(kinds(SWALLOW_NEXT), ["SWALLOW_NEXT"])

    def test_continue_on_error_without_warning_is_flagged(self):
        self.assertEqual(kinds(COE_SILENT), ["CONTINUE_ON_ERROR"])

    def test_continue_on_error_with_warning_is_clean(self):
        self.assertEqual(kinds(COE_WARNED), [])

    def test_allow_marker_suppresses(self):
        self.assertEqual(kinds(ALLOWED), [])

    def test_comment_lines_are_ignored(self):
        text = "# bash .github/scripts/safe_push.sh || true\n"
        self.assertEqual(kinds(text), [])


if __name__ == "__main__":
    unittest.main()
