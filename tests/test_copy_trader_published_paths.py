#!/usr/bin/env python3
"""Invariants for copy-trader-intelligence's published path list.

Measured 2026-12-25: `_ct_ae_files` listed alpha_engine/data/active_picks.json
directly under a comment calling it "not committed by design ... gitignored".
The alpha_engine copy is tracked on main and NOT ignored; the
copy_trader_intel/data copy is ignored and untracked. The comment made the two
read as one file and invited a "cleanup" that would silently stop copy-trader
picks from being published.

These tests pin the distinction so the list cannot be edited on that misreading.
"""

import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "copy-trader-intelligence.yml"

AE_ACTIVE = "alpha_engine/data/active_picks.json"
CT_ACTIVE = "copy_trader_intel/data/active_picks.json"


def _workflow_text():
    return WORKFLOW.read_text(encoding="utf-8")


def _ct_ae_files():
    """Entries of the shell `_ct_ae_files="..."` list, in order."""
    text = _workflow_text()
    m = re.search(r'_ct_ae_files="(.*?)"', text, re.S)
    if not m:
        raise AssertionError("_ct_ae_files list not found in the workflow")
    return [line.strip() for line in m.group(1).splitlines() if line.strip()]


def _git(*args):
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args],
        capture_output=True, text=True, timeout=120,
    )


class TestCopyTraderPublishedPaths(unittest.TestCase):
    def test_alpha_engine_active_picks_stays_listed(self):
        """It is the file this workflow owns a slice of; dropping it stops publishing."""
        self.assertIn(AE_ACTIVE, _ct_ae_files())

    def test_gitignored_copy_trader_active_picks_is_never_listed(self):
        """The copy_trader_intel copy is gitignored - listing it would stage junk."""
        self.assertNotIn(CT_ACTIVE, _ct_ae_files())

    def test_the_two_active_picks_copies_differ_in_ignore_status(self):
        """The premise of the comment: same basename, opposite tracking status."""
        ae = _git("check-ignore", "-q", AE_ACTIVE)
        ct = _git("check-ignore", "-q", CT_ACTIVE)
        if ae.returncode not in (0, 1) or ct.returncode not in (0, 1):
            self.skipTest("git check-ignore unavailable here")
        self.assertEqual(ae.returncode, 1, "alpha_engine copy must NOT be ignored")
        self.assertEqual(ct.returncode, 0, "copy_trader_intel copy must BE ignored")

    def test_comment_does_not_call_the_listed_file_uncommitted(self):
        """A comment saying 'not committed by design' above the entry is the bug."""
        text = _workflow_text()
        head = text.split('_ct_ae_files="', 1)[0]
        tail = head[-1200:]
        self.assertNotIn(
            "Not committed by design: active_picks.json", tail,
            "the comment above _ct_ae_files must not call active_picks.json uncommitted",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
