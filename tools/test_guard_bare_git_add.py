#!/usr/bin/env python3
"""Unit tests for tools/guard_bare_git_add.py.

Run: python3 tools/test_guard_bare_git_add.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from guard_bare_git_add import (  # noqa: E402
    ALLOW_MARKER,
    main,
    scan_repo,
    scan_text,
)

REPO_ROOT = Path(__file__).resolve().parent.parent

# Shape taken from .github/workflows/multi-asset-scanner.yml before the fix.
STALE_TREE_BLOCK = """
name: scan
on: {schedule: [{cron: '0 * * * *'}]}
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - name: Commit and push changes
        run: |
          git config user.name "github-actions[bot]"
          git add -A
          git diff --cached --quiet && exit 0
          git commit -m "Auto-update [skip ci]"
          bash .github/scripts/safe_push.sh
"""

SCOPED_BLOCK = """
jobs:
  scan:
    steps:
      - run: |
          git add -A -- alpha_engine/data reports
          git commit -m "scoped [skip ci]"
"""


class ScanTextTests(unittest.TestCase):
    def test_bare_add_all_is_flagged(self):
        v = scan_text(STALE_TREE_BLOCK, "wf.yml")
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["line"], 11)
        self.assertIn("whole tree", v[0]["reason"])

    def test_scoped_add_all_is_clean(self):
        self.assertEqual(scan_text(SCOPED_BLOCK, "wf.yml"), [])

    def test_add_dot_is_flagged(self):
        self.assertEqual(len(scan_text("          git add .\n", "w.yml")), 1)

    def test_add_dot_with_path_is_clean(self):
        self.assertEqual(scan_text("          git add ./data/x.json\n", "w.yml"), [])

    def test_add_all_dash_dash_path_is_clean(self):
        self.assertEqual(scan_text("          git add --all -- data\n", "w.yml"), [])

    def test_add_all_dash_dash_alone_is_flagged(self):
        self.assertEqual(len(scan_text("          git add -A --\n", "w.yml")), 1)

    def test_commit_am_is_flagged(self):
        self.assertEqual(len(scan_text('          git commit -am "x [skip ci]"\n', "w")), 1)

    def test_commit_a_is_flagged(self):
        self.assertEqual(len(scan_text('          git commit -a -m "x"\n', "w")), 1)

    def test_commit_m_is_clean(self):
        self.assertEqual(scan_text('          git commit -m "x"\n', "w"), [])

    def test_plain_add_of_file_is_clean(self):
        self.assertEqual(scan_text("          git add data/x.json\n", "w"), [])

    def test_allow_marker_same_line(self):
        text = "          git add -A  # guard-bare-git-add: allow whole-tree refresh\n"
        self.assertEqual(scan_text(text, "w"), [])

    def test_allow_marker_previous_line(self):
        text = (
            "          # guard-bare-git-add: allow mirrors a full release tree\n"
            "          git add -A\n"
        )
        self.assertEqual(scan_text(text, "w"), [])

    def test_step_label_containing_pattern_is_ignored(self):
        # This exact label made the guard flag its own workflow on first CI run.
        text = "      - name: No bare `git add -A` / `git commit -a`\n        run: python3 tools/guard_bare_git_add.py\n"
        self.assertEqual(scan_text(text, "w"), [])

    def test_inline_run_with_bare_add_is_still_flagged(self):
        text = "      - name: ok label\n        run: git add -A\n"
        self.assertEqual(len(scan_text(text, "w")), 1)

    def test_unrelated_allow_marker_does_not_apply(self):
        text = (
            "          # guard-bare-git-add: allow something else\n"
            "          echo hi\n"
            "          git add -A\n"
        )
        self.assertEqual(len(scan_text(text, "w")), 1)


class RepoScanTests(unittest.TestCase):
    def test_repo_is_clean_after_fix(self):
        """The real tree must be clean; this is the regression that matters."""
        violations = scan_repo(REPO_ROOT)
        self.assertEqual(
            violations,
            [],
            "bare git add -A reintroduced:\n"
            + "\n".join(f"  {v['file']}:{v['line']} {v['text']}" for v in violations),
        )

    def test_known_violation_is_caught_in_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "scripts").mkdir(parents=True)
            (root / ".github" / "workflows" / "bad.yml").write_text(
                STALE_TREE_BLOCK, encoding="utf-8"
            )
            (root / ".github" / "scripts" / "bad.sh").write_text(
                "#!/bin/bash\ngit add -A\n", encoding="utf-8"
            )
            v = scan_repo(root)
            self.assertEqual({x["file"] for x in v}, {".github/workflows/bad.yml", ".github/scripts/bad.sh"})


class BlanketTheirsCheckoutTests(unittest.TestCase):
    """A directory-wide `git checkout --theirs` stages an upstream directory."""

    def test_flags_trailing_slash_directory_checkout(self):
        text = """
        run: |
          git checkout --theirs -- alpha_engine/data/ 2>/dev/null || true
          git add alpha_engine/data/ 2>/dev/null || true
        """
        hits = scan_text(text, "w.yml")
        self.assertEqual(len(hits), 1)
        self.assertIn("--theirs", hits[0]["reason"])

    def test_flags_ours_variant(self):
        hits = scan_text("git checkout --ours -- reports/\n", "w.yml")
        self.assertEqual(len(hits), 1)

    def test_allows_per_file_recovery(self):
        text = 'git checkout --ours -- "$f" 2>/dev/null || true\n'
        self.assertEqual(scan_text(text, "w.yml"), [])

    def test_allows_scoped_directory_list(self):
        # The sanctioned pattern: name the directories this job owns, no
        # blanket trailing-slash recovery.
        text = "git checkout --theirs -- alpha_engine/data copy_trader_intel/data 2>/dev/null\n"
        self.assertEqual(scan_text(text, "w.yml"), [])

    def test_plain_merge_is_not_flagged(self):
        text = "git pull --no-rebase -X theirs origin main 2>/dev/null || true\n"
        self.assertEqual(scan_text(text, "w.yml"), [])

    def test_marker_allows_it(self):
        text = (
            "# guard-bare-git-add: allow deployment branch mirrors the whole tree\n"
            "git checkout --theirs -- battleground/\n"
        )
        self.assertEqual(scan_text(text, "w.yml"), [])


class RebaseAbortTests(unittest.TestCase):
    """An unguarded `git rebase --abort` kills the step with exit 128.

    Shape of .github/workflows/multi-asset-scanner.yml before the 2026-12-06 fix:
    under `bash -e`, a `|| { ... }` group still runs with errexit on, so the
    group's first command decides the step's fate. Reproduced: the step exited
    128 with no output and the commit was never pushed.
    """

    BUGGY = """
          for i in 1 2 3 4 5; do
            git pull --rebase -X theirs origin main 2>/dev/null || {
              git rebase --abort 2>/dev/null
              git pull --no-rebase -X theirs origin main 2>/dev/null || true
            }
            bash .github/scripts/safe_push.sh && break
          done
    """

    FIXED = """
          for i in 1 2 3 4 5; do
            if ! git pull --rebase -X theirs origin main; then
              git rebase --abort 2>/dev/null || true
              git pull --no-rebase -X theirs origin main 2>/dev/null || true
            fi
            bash .github/scripts/safe_push.sh && break
          done
    """

    def test_flags_unguarded_abort(self):
        hits = scan_text(self.BUGGY, "w.yml")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["line"], 4)
        self.assertIn("rebase --abort", hits[0]["reason"])

    def test_allows_guarded_abort(self):
        self.assertEqual(scan_text(self.FIXED, "w.yml"), [])

    def test_allows_colon_guard(self):
        self.assertEqual(
            scan_text("git rebase --abort 2>/dev/null || :\n", "w.yml"), []
        )

    def test_comment_mention_is_not_flagged(self):
        text = "# never write git rebase --abort 2>/dev/null here\n"
        self.assertEqual(scan_text(text, "w.yml"), [])

    def test_shipped_workflows_are_clean(self):
        violations = scan_repo(REPO_ROOT)
        self.assertEqual(
            [v for v in violations if "rebase --abort" in v["reason"]], []
        )


class MainTests(unittest.TestCase):
    def test_exit_codes(self):
        self.assertEqual(main(["--root", str(REPO_ROOT)]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github" / "workflows").mkdir(parents=True)
            (root / ".github" / "workflows" / "bad.yml").write_text(
                STALE_TREE_BLOCK, encoding="utf-8"
            )
            self.assertEqual(main(["--root", str(root)]), 1)
        self.assertEqual(main(["--root", "/nonexistent-guard-path"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
