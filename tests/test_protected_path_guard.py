"""Tests for tools/protected_path_guard.py.

Deliberately stdlib-only (unittest): this box has no pytest installed, and the
guard must be runnable by any agent without a dependency install. pytest also
collects these, so `python -m pytest tests/` picks them up in CI.

The regression case this suite exists for is `50fafa8eb274`, which deleted four
files another commit had added 54 seconds earlier. See
tests/test_protected_path_guard.py::test_reports_the_2026_12_05_regression_shape
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "protected_path_guard.py"


class Repo:
    """A disposable git repo."""

    def __init__(self):
        self.path = Path(tempfile.mkdtemp(prefix="ppg-"))
        self.git("init", "-q")
        self.git("config", "user.email", "guard@example.invalid")
        self.git("config", "user.name", "guard test")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "rename.renames", "true")
        # Deterministic default branch name across git versions.
        self.git("checkout", "-q", "-b", "main")

    def git(self, *args):
        proc = subprocess.run(
            ("git", "-C", str(self.path)) + args,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise AssertionError(
                "git %s failed: %s" % (" ".join(args), proc.stderr.strip())
            )
        return proc.stdout.strip()

    def write(self, relpath, content="content\n"):
        target = self.path / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def rm(self, relpath):
        (self.path / relpath).unlink()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def cleanup(self):
        shutil.rmtree(self.path, ignore_errors=True)


class GuardTestCase(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        # A baseline commit that is never part of the range under test.
        self.repo.write("README.md", "baseline\n")
        self.base = self.repo.commit("baseline")

    def tearDown(self):
        self.repo.cleanup()

    def run_guard(self, *extra, head="HEAD"):
        return subprocess.run(
            (sys.executable, str(TOOL), "--repo", str(self.repo.path),
             "--base", self.base, "--head", head) + tuple(extra),
            capture_output=True,
            text=True,
            timeout=120,
        )

    def assert_violation(self, relpath, result=None):
        result = result or self.run_guard()
        self.assertEqual(
            result.returncode, 1,
            "expected a violation for %s, got rc=%d\n%s\n%s"
            % (relpath, result.returncode, result.stdout, result.stderr),
        )
        self.assertIn(relpath, result.stdout)
        return result

    def assert_clean(self, result=None):
        result = result or self.run_guard()
        self.assertEqual(
            result.returncode, 0,
            "expected clean, got rc=%d\n%s\n%s"
            % (result.returncode, result.stdout, result.stderr),
        )
        return result


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
class MergeBaseRangeTests(GuardTestCase):
    """A PR must be measured from the merge base, not from the base branch tip.

    kanban t_4db13b88: on `pull_request` the guard is handed base.sha, which is
    the base branch TIP at event time -- not the commit the branch was cut from.
    Any protected file another agent added to the base branch after the cut is
    absent from the head, so a two-dot diff reported it as DELETED and the guard
    failed PRs that touched nothing under a protected root. The range a PR
    actually introduced is merge-base(base, head)..head.
    """

    def _cut_answers_main_advancing(self, protected_at_cut=False, delete_at_head=False):
        if protected_at_cut:
            self.repo.write("updates/preexisting.md")
            self.repo.commit("branch point gains a protected file")
        self.repo.git("checkout", "-q", "-b", "feature")
        # Another agent advances main AFTER this branch was cut.
        self.repo.git("checkout", "-q", "main")
        self.repo.write("updates/added-on-main.md")
        base_tip = self.repo.commit("main advances after the branch point")
        self.repo.git("checkout", "-q", "feature")
        if delete_at_head:
            self.repo.rm("updates/preexisting.md")
        else:
            self.repo.write("README.md", "unrelated edit\n")
        head = self.repo.commit("feature change")
        return base_tip, head

    def _run(self, base_tip, head):
        return subprocess.run(
            (sys.executable, str(TOOL), "--repo", str(self.repo.path),
             "--base", base_tip, "--head", head),
            capture_output=True, text=True, timeout=120,
        )

    def test_base_tip_advanced_after_the_branch_point_is_not_a_deletion(self):
        base_tip, head = self._cut_answers_main_advancing()
        result = self._run(base_tip, head)
        self.assertEqual(
            result.returncode, 0,
            "a file added to the base branch after the cut is not a deletion by "
            "this branch:\n%s\n%s" % (result.stdout, result.stderr))
        self.assertNotIn("added-on-main.md", result.stdout)
        # The run must say which commit it measured from, so a green result
        # cannot hide that it used the base tip.
        self.assertIn("merge-base", result.stdout)

    def test_a_real_deletion_after_main_advanced_is_still_a_violation(self):
        base_tip, head = self._cut_answers_main_advancing(
            protected_at_cut=True, delete_at_head=True)
        result = self._run(base_tip, head)
        self.assertEqual(
            result.returncode, 1,
            "the branch really did delete a protected file:\n%s\n%s"
            % (result.stdout, result.stderr))
        self.assertIn("updates/preexisting.md", result.stdout)
        # ...and the narrowing must not widen back out to unrelated main commits.
        self.assertNotIn("added-on-main.md", result.stdout)


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
class DeletionDetectionTests(GuardTestCase):
    def test_each_protected_root_is_covered(self):
        for relpath in (
            "updates/2026-12-05-some-fix.md",
            "research/theory_lab/registry_daily_ledger.json",
            "docs/strategy_hub/strategies.json",
        ):
            with self.subTest(relpath=relpath):
                self.repo.write(relpath, "{}\n")
                self.base = self.repo.commit("add %s" % relpath)
                self.repo.rm(relpath)
                self.repo.commit("delete %s" % relpath)
                self.assert_violation(relpath)
                self.tearDown()
                self.setUp()

    def test_unprotected_deletion_is_ignored(self):
        self.repo.write("tools/unrelated.py", "x = 1\n")
        self.base = self.repo.commit("add tool")
        self.repo.rm("tools/unrelated.py")
        self.repo.commit("delete tool")
        self.assert_clean()

    def test_modification_is_not_a_deletion(self):
        self.repo.write("updates/note.md", "one\n")
        self.base = self.repo.commit("add note")
        self.repo.write("updates/note.md", "two\n")
        self.repo.commit("edit note")
        self.assert_clean()

    def test_rename_inside_protected_root_is_not_deletion(self):
        self.repo.write("updates/old-name.md", "same bytes\n")
        self.base = self.repo.commit("add note")
        self.repo.git("mv", "updates/old-name.md", "updates/new-name.md")
        self.repo.commit("rename note")
        self.assert_clean()

    def test_reports_the_deleting_commit(self):
        self.repo.write("updates/keep-me.md", "x\n")
        self.base = self.repo.commit("add keep-me")
        self.repo.rm("updates/keep-me.md")
        self.repo.commit("the commit that loses data")
        result = self.assert_violation("updates/keep-me.md")
        self.assertIn("the commit that loses data", result.stdout)

    def test_counts_multiple_violations(self):
        self.repo.write("updates/a.md", "a\n")
        self.repo.write("research/theory_lab/b.json", "{}\n")
        self.base = self.repo.commit("add two")
        self.repo.rm("updates/a.md")
        self.repo.rm("research/theory_lab/b.json")
        self.repo.commit("delete two")
        result = self.run_guard()
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 protected path(s) deleted", result.stdout)


class AllowanceTests(GuardTestCase):
    def setUp(self):
        super().setUp()
        self.repo.write("updates/superseded.md", "old\n")
        self.base = self.repo.commit("add superseded note")
        self.repo.rm("updates/superseded.md")

    def test_trailer_allows_the_named_path(self):
        self.repo.commit(
            "prune superseded note\n\nProtected-Delete: updates/superseded.md"
        )
        result = self.assert_clean()
        self.assertIn("allowed by", result.stdout)

    def test_trailer_for_a_different_path_does_not_allow(self):
        self.repo.commit(
            "prune\n\nProtected-Delete: updates/something-else.md"
        )
        self.assert_violation("updates/superseded.md")

    def test_trailer_glob_allows(self):
        self.repo.commit("prune\n\nProtected-Delete: updates/*.md")
        self.assert_clean()

    def test_trailer_directory_prefix_allows_beneath(self):
        self.repo.write("research/theory_lab/ledger.json", "{\"n\": 1}\n")
        self.base = self.repo.commit("add ledger")
        self.repo.rm("research/theory_lab/ledger.json")
        self.repo.commit("rotate ledgers\n\nProtected-Delete: research/theory_lab/")
        self.assert_clean()

    def test_cli_allow_glob(self):
        self.repo.commit("prune without trailer")
        self.assert_violation("updates/superseded.md")
        allowed_base = self.repo.git("rev-parse", "HEAD~1")
        result = subprocess.run(
            (sys.executable, str(TOOL), "--repo", str(self.repo.path),
             "--base", allowed_base, "--head", "HEAD", "--allow", "updates/*.md"),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_trailer_is_case_insensitive(self):
        self.repo.commit("prune\n\nprotected-delete: updates/superseded.md")
        self.assert_clean()


class UndecidableRangeTests(GuardTestCase):
    def test_zero_base_is_a_skip_not_a_failure(self):
        result = subprocess.run(
            (sys.executable, str(TOOL), "--repo", str(self.repo.path),
             "--base", "0" * 40, "--head", "HEAD"),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("skipped", result.stdout)

    def test_missing_base_is_a_skip_not_a_failure(self):
        result = subprocess.run(
            (sys.executable, str(TOOL), "--repo", str(self.repo.path),
             "--base", "deadbeef" * 5, "--head", "HEAD"),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("skipped", result.stdout)

    def test_missing_head_is_a_configuration_error(self):
        """A head we cannot see must fail, not silently pass.

        Regression: on pull_request, actions/checkout gives the MERGE ref, so
        head.sha was absent and the first version exited 0 having checked
        nothing. Undecidable base is a skip; undecidable head is a bug.
        """
        result = subprocess.run(
            (sys.executable, str(TOOL), "--repo", str(self.repo.path),
             "--base", self.base, "--head", "cafebabe" * 5),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("cannot check this range", result.stderr)

    def test_clean_range_exits_zero(self):
        self.repo.write("tools/another.py", "y = 2\n")
        self.repo.commit("add an unrelated file")
        self.assert_clean()


class RegressionShapeTests(GuardTestCase):
    def test_reports_the_2026_12_05_regression_shape(self):
        """The exact failure: four paths added, then deleted in a later commit.

        `50fafa8eb274` deleted all four 54 seconds after `f22c7fad2cb` added
        them, and `safe_push.sh`'s count-based MASS_DELETE_LIMIT=15 could not
        see four deletions. The path-based rule must.
        """
        paths = (
            "research/theory_lab/etf_momentum_sweep.json",
            "research/theory_lab/registry_daily_ledger.json",
            "research/theory_lab/unblocked_ledger.json",
            "updates/strategy_exploration_2026-12-05.md",
        )
        for path in paths:
            self.repo.write(path, '{"rows": []}\n')
        added = self.repo.commit("strategy exploration run")
        for path in paths:
            self.repo.rm(path)
        self.repo.commit("unrelated auto-update that carried a stale tree")

        result = subprocess.run(
            (sys.executable, str(TOOL), "--repo", str(self.repo.path),
             "--base", added, "--head", "HEAD"),
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("4 protected path(s) deleted", result.stdout)
        for path in paths:
            self.assertIn(path, result.stdout)

        # And the count-based rule that already exists would NOT have fired.
        self.assertLess(len(paths), 15)


<<<<<<< HEAD
=======
class StaleBranchRangeTests(GuardTestCase):
    """A stale PR branch must not inherit the base branch's history.

    Regression: PR #1549 forked 1607 commits behind main's tip. Main added 14
    protected files after the fork, so diffing the base branch TIP against the
    stale head reported all 14 as "deletions" the PR never made. The workflow
    now resolves the merge base first, so the range is the PR's own diff. This
    pins all three halves of that: the stale range reproduces the false
    positive, the merge-base range is clean, and a deletion the branch really
    makes is still reported.
    """

    def fork_and_moved_main(self):
        self.repo.write("updates/keep-me.md", "keep\n")
        fork = self.repo.commit("fork point")
        self.repo.git("checkout", "-q", "-b", "pr", fork)
        self.repo.write("tools/pr_change.py", "x = 1\n")
        head = self.repo.commit("PR work")
        # main moves on and adds a protected note after the fork.
        self.repo.git("checkout", "-q", "main")
        self.repo.write("updates/main-only.md", "added later on main\n")
        base_tip = self.repo.commit("main adds a note")
        self.repo.git("checkout", "-q", "pr")
        return fork, base_tip, head

    def run_range(self, base, head, merge_base=None):
        cmd = [sys.executable, str(TOOL), "--repo", str(self.repo.path),
               "--base", base, "--head", head]
        if merge_base is not None:
            cmd += ["--merge-base", merge_base]
        return subprocess.run(
            tuple(cmd),
            capture_output=True,
            text=True,
            timeout=120,
        )

    def test_base_tip_false_positives_on_a_stale_branch(self):
        fork, base_tip, head = self.fork_and_moved_main()
        # Reproduce the false positive by forcing the base-tip as the effective
        # merge base: the stale range then reports main's additions as
        # deletions (rc=1). The default (auto-resolved) range is covered by
        # test_default_resolution_is_clean.
        result = self.run_range(base_tip, head, merge_base=base_tip)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("updates/main-only.md", result.stdout)

    def test_default_resolution_is_clean(self):
        fork, base_tip, head = self.fork_and_moved_main()
        # Default: the tool resolves the merge base itself, so the stale base
        # tip does not produce the false positives; the range is the PR's own diff.
        result = self.run_range(base_tip, head)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("updates/main-only.md", result.stdout)

    def test_merge_base_range_is_clean(self):
        fork, base_tip, head = self.fork_and_moved_main()
        merge_base = self.repo.git("merge-base", base_tip, head)
        self.assertEqual(merge_base, fork)
        result = self.run_range(merge_base, head)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_merge_base_still_reports_a_real_deletion(self):
        fork, base_tip, head = self.fork_and_moved_main()
        self.repo.rm("updates/keep-me.md")
        head = self.repo.commit("PR deletes the note on purpose")
        merge_base = self.repo.git("merge-base", base_tip, head)
        self.assertEqual(merge_base, fork)
        result = self.run_range(merge_base, head)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("updates/keep-me.md", result.stdout)


>>>>>>> origin/main
if __name__ == "__main__":
    unittest.main(verbosity=2)
