"""Tests for tools/guard_worktree_rm.py.

Stdlib-only (unittest; pytest collects it too), no network, no dependence on
this machine's layout: every case builds its own throwaway repo, adds one real
`git worktree add` child, and asks the guard about paths relative to it.

The regression these pin is the `rm -rf C:/c` that deleted tracked files inside
`C:/c/tmp/wt-dbreaper` and `C:/c/tmp/wt-fcapi-login`. See
tests/test_guard_worktree_rm.py::test_refuses_the_parent_of_a_worktree.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "guard_worktree_rm.py"


def _git(path, *args):
    proc = subprocess.run(
        ("git", "-C", str(path)) + args,
        capture_output=True,
        text=True,
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        raise AssertionError(
            "git %s failed in %s: %s" % (" ".join(args), path, proc.stderr.strip())
        )
    return proc.stdout.strip()


class Sandbox:
    """A temp root holding a repo and one real child worktree beside it.

    Layout (the shape of the 2026-12-24 incident, one level up):

        <root>/            <- the "parent" an over-broad rm deletes
          repo/            <- primary worktree of the temp repo
          child/           <- registered worktree of repo
            nested/file.txt
    """

    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="wgw-")).resolve()
        self.repo = self.root / "repo"
        self.child = self.root / "child"
        self.repo.mkdir()
        self.git(self.repo, "init", "-q")
        self.git(self.repo, "config", "user.email", "guard@example.invalid")
        self.git(self.repo, "config", "user.name", "guard test")
        self.git(self.repo, "config", "commit.gpgsign", "false")
        self.git(self.repo, "checkout", "-q", "-b", "main")
        (self.repo / "tracked.txt").write_text("seed\n", encoding="utf-8")
        self.git(self.repo, "add", "tracked.txt")
        self.git(self.repo, "commit", "-q", "-m", "seed")
        self.git(self.repo, "worktree", "add", "-q", str(self.child), "-b", "child")
        self.nested = self.child / "nested"
        self.nested.mkdir()
        (self.nested / "file.txt").write_text("x\n", encoding="utf-8")

    @staticmethod
    def git(path, *args):
        return _git(path, *args)

    def close(self):
        shutil.rmtree(str(self.root), ignore_errors=True)


class GuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not TOOL.is_file():
            raise AssertionError("missing %s" % TOOL)
        cls.sandbox = Sandbox()

    @classmethod
    def tearDownClass(cls):
        cls.sandbox.close()

    # -- helpers ----------------------------------------------------------- #

    def run_guard(self, paths, cwd=None):
        """Run the guard CLI the way the fleet calls it."""
        argv = [sys.executable, str(TOOL), "--check"] + [str(p) for p in paths]
        proc = subprocess.run(
            argv,
            cwd=str(cwd or self.sandbox.repo),
            capture_output=True,
            text=True,
            timeout=180,
            stdin=subprocess.DEVNULL,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def assert_refused(self, code, out, worktree):
        self.assertEqual(code, 1, "expected refusal, got %d\n%s" % (code, out))
        self.assertIn("REFUSED", out)
        self.assertIn(str(worktree), out)
        self.assertIn("git worktree list --porcelain", out)

    # -- refusal: the three directions ------------------------------------- #

    def test_refuses_the_parent_of_a_worktree(self):
        """`rm -rf <root>` is the incident: root contains the child worktree."""
        code, out, _ = self.run_guard([self.sandbox.root])
        self.assert_refused(code, out, self.sandbox.child)
        self.assertIn("CONTAINS the registered worktree", out)

    def test_refuses_the_child_worktree_itself(self):
        code, out, _ = self.run_guard([self.sandbox.child])
        self.assert_refused(code, out, self.sandbox.child)
        self.assertIn(
            "IS the registered worktree %s" % self.sandbox.child, out
        )
        # The child and its repo are one repository: cwd and the target's
        # ancestor both probe it, and that must not print the listing twice.
        self.assertEqual(out.count("git worktree list --porcelain ("), 1, out)

    def test_refuses_a_path_inside_the_child_worktree(self):
        code, out, _ = self.run_guard([self.sandbox.nested / "file.txt"])
        self.assert_refused(code, out, self.sandbox.child)
        self.assertIn("is INSIDE the registered worktree", out)

    def test_refuses_the_primary_worktree_too(self):
        code, out, _ = self.run_guard([self.sandbox.repo])
        self.assert_refused(code, out, self.sandbox.repo)

    def test_refuses_a_path_inside_the_child_that_does_not_exist(self):
        """A delete target is often already gone; resolution must not bail."""
        code, out, _ = self.run_guard([self.sandbox.child / "gone" / "deeper"])
        self.assert_refused(code, out, self.sandbox.child)

    # -- refusal regardless of where the guard runs ------------------------ #

    def test_works_from_inside_the_child_worktree(self):
        code, out, _ = self.run_guard([self.sandbox.root], cwd=self.sandbox.child)
        self.assert_refused(code, out, self.sandbox.child)

    def test_works_from_the_repo_root_of_the_child(self):
        """Checking the child from inside the child finds the repo's list."""
        code, out, _ = self.run_guard(["."], cwd=self.sandbox.child / "nested")
        self.assert_refused(code, out, self.sandbox.child)

    # -- acceptance -------------------------------------------------------- #

    def test_allows_an_unrelated_sibling_temp_dir(self):
        sibling = Path(tempfile.mkdtemp(prefix="wgw-free-")).resolve()
        try:
            code, out, err = self.run_guard([sibling])
            self.assertEqual(code, 0, "expected acceptance, got %d\n%s\n%s"
                             % (code, out, err))
            self.assertNotIn("REFUSED", out)
        finally:
            shutil.rmtree(str(sibling), ignore_errors=True)

    def test_allows_a_sibling_dir_whose_name_extends_the_worktree_name(self):
        """`<root>/child-extra` is not inside `<root>/child`; prefixes lie."""
        sibling = self.sandbox.root / "child-extra"
        sibling.mkdir()
        try:
            code, out, err = self.run_guard([sibling])
            self.assertEqual(code, 0, "expected acceptance, got %d\n%s\n%s"
                             % (code, out, err))
        finally:
            shutil.rmtree(str(sibling), ignore_errors=True)

    def test_allows_a_file_outside_every_worktree(self):
        loose = self.sandbox.root / "loose.txt"
        loose.write_text("x\n", encoding="utf-8")
        try:
            code, out, _ = self.run_guard([loose])
            self.assertEqual(code, 0, "expected acceptance, got %d\n%s" % (code, out))
        finally:
            loose.unlink()

    # -- mixed batch and usage -------------------------------------------- #

    def test_mixed_batch_reports_only_the_offending_path(self):
        safe = Path(tempfile.mkdtemp(prefix="wgw-mixed-")).resolve()
        try:
            code, out, _ = self.run_guard([safe, self.sandbox.child])
            self.assertEqual(code, 1)
            self.assertIn("1 of 2 path(s)", out)
            self.assertIn(str(self.sandbox.child), out)
            self.assertNotIn(str(safe), out)
        finally:
            shutil.rmtree(str(safe), ignore_errors=True)

    def test_no_paths_is_a_usage_error(self):
        proc = subprocess.run(
            [sys.executable, str(TOOL), "--check"],
            cwd=str(self.sandbox.repo),
            capture_output=True,
            text=True,
            timeout=120,
            stdin=subprocess.DEVNULL,
        )
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
