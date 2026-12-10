#!/usr/bin/env python3
"""Pins the vacuous-pass defect in tools/assert_model_freshness.py.

Measured 2026-12-10 in ml-staleness-watchdog run 48559097089 (schedule, success):

    [OK ] alpha_engine/data/rf_model.pkl    age=0.00d    source=mtime
    Summary: 10 fresh, 0 stale, 2 missing, 0 skipped

`actions/checkout` sets every tracked file's mtime to checkout time, so `source=mtime`
made every git-tracked artifact 0.00 days old. The watchdog is `--warn-only` on top of
that, so it could not fail twice over - while the champion model is months old.

Fix: derive the age from the file's last commit, falling back to mtime only when git
cannot answer.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import assert_model_freshness as amf


class GitAgeTests(unittest.TestCase):
    def setUp(self):
        self._orig_root = amf.REPO_ROOT
        self.addCleanup(lambda: setattr(amf, "REPO_ROOT", self._orig_root))

    def _repo_with_old_commit(self, days_old: int) -> Path:
        d = Path(tempfile.mkdtemp())
        env = dict(os.environ)
        stamp = f"@{int((datetime.now(timezone.utc) - timedelta(days=days_old)).timestamp())} +0000"
        env["GIT_AUTHOR_DATE"] = stamp
        env["GIT_COMMITTER_DATE"] = stamp
        subprocess.run(["git", "init", "-q"], cwd=d, check=True, env=env)
        (d / "artifact.pkl").write_bytes(b"model")
        subprocess.run(["git", "add", "artifact.pkl"], cwd=d, check=True, env=env)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "old"],
                       cwd=d, check=True, env=env)
        return d

    def test_age_comes_from_the_commit_not_the_checkout(self):
        root = self._repo_with_old_commit(240)
        amf.REPO_ROOT = root
        r = amf.check_artifact("artifact.pkl", None, datetime.now(timezone.utc), 7.0)
        self.assertEqual(r["source"], "git", "mtime is the checkout time in CI; age must come from git")
        self.assertGreater(r["age_days"], 200, "a 240-day-old commit must not report 0.00d")
        self.assertEqual(r["status"], "stale")

    def test_zero_days_is_not_reported_for_an_old_commit(self):
        root = self._repo_with_old_commit(30)
        amf.REPO_ROOT = root
        r = amf.check_artifact("artifact.pkl", None, datetime.now(timezone.utc), 7.0)
        self.assertNotAlmostEqual(r["age_days"] or 0, 0.0, places=2)
        self.assertEqual(r["status"], "stale")

    def test_fresh_commit_is_fresh(self):
        root = self._repo_with_old_commit(0)
        amf.REPO_ROOT = root
        r = amf.check_artifact("artifact.pkl", None, datetime.now(timezone.utc), 7.0)
        self.assertLess(r["age_days"], 1.0)
        self.assertEqual(r["status"], "fresh")

    def test_untracked_file_falls_back_to_mtime(self):
        root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        (root / "untracked.pkl").write_bytes(b"x")
        amf.REPO_ROOT = root
        r = amf.check_artifact("untracked.pkl", None, datetime.now(timezone.utc), 7.0)
        self.assertEqual(r["source"], "mtime", "an uncommitted file has no git date; mtime is the honest fallback")

    def test_missing_artifact_still_missing(self):
        amf.REPO_ROOT = Path(tempfile.mkdtemp())
        r = amf.check_artifact("nope.pkl", None, datetime.now(timezone.utc), 7.0)
        self.assertEqual(r["status"], "missing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
