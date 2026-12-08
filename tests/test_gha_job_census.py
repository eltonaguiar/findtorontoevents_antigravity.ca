"""Tests for tools/gha_job_census.py.

Stdlib-only (unittest), like the rest of the guard suites here: the tool must be
runnable on any box with python3 and no dependency install. pytest collects these
too.

The numbers under test are the real ones from the 2026-12-08 census, so a
regression in the rate arithmetic shows up as a changed flag on a workflow we
already know the answer for.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "gha_job_census.py"
sys.path.insert(0, str(ROOT / "tools"))

import gha_job_census as census  # noqa: E402


def run(workflow, conclusion, run_id, repo="o/r", created_at=None):
    return {
        "run_id": str(run_id),
        "repo": repo,
        "workflow": workflow,
        "conclusion": conclusion,
        "branch": "main",
        "created_at": created_at or "2026-12-08T05:00:00Z",
    }


def hardening_gates_window():
    """The real shape: 40 runs, 31 failures, 7 successes, 2 still in flight."""
    runs = []
    rid = 1
    for _ in range(31):
        runs.append(run("hardening gates", "failure", rid))
        rid += 1
    for _ in range(7):
        runs.append(run("hardening gates", "success", rid))
        rid += 1
    for _ in range(2):
        runs.append(run("hardening gates", None, rid))
        rid += 1
    return runs


class RateArithmeticTests(unittest.TestCase):
    def test_reproduces_the_hardening_gates_rate(self):
        report = census.analyse(hardening_gates_window(), {})
        row = report["workflows"][0]
        self.assertEqual(row["runs"], 40)
        self.assertEqual(row["in_flight"], 2)
        self.assertEqual(row["denominator"], 38)  # 40 - 2 in flight, 0 cancelled
        self.assertEqual(row["failure"], 31)
        self.assertAlmostEqual(row["failure_rate"], 31 / 38, places=4)
        self.assertTrue(row["flagged"])
        self.assertEqual(report["flagged_count"], 1)

    def test_cancelled_runs_leave_the_denominator(self):
        runs = (
            [run("CI", "success", i) for i in range(3)]
            + [run("CI", "failure", 10 + i) for i in range(3)]
            + [run("CI", "cancelled", 20 + i) for i in range(4)]
        )
        row = census.analyse(runs, {})["workflows"][0]
        self.assertEqual(row["cancelled"], 4)
        # 3/6 = 50%, not 3/10 = 30%: the cancels were never verdicts.
        self.assertEqual(row["denominator"], 6)
        self.assertAlmostEqual(row["failure_rate"], 0.5, places=4)
        self.assertFalse(row["flagged"], "exactly at the threshold is not above it")

    def test_all_cancelled_has_no_rate_and_is_not_flagged(self):
        runs = [run("flaky", "cancelled", i) for i in range(6)]
        row = census.analyse(runs, {})["workflows"][0]
        self.assertIsNone(row["failure_rate"])
        self.assertFalse(row["flagged"])
        self.assertIn("no verdicts", row["flag_reason"])

    def test_min_runs_guard_suppresses_a_tiny_sample(self):
        runs = [run("new", "failure", 1), run("new", "failure", 2)]
        report = census.analyse(runs, {}, min_runs=5)
        row = report["workflows"][0]
        self.assertAlmostEqual(row["failure_rate"], 1.0, places=4)
        self.assertFalse(row["flagged"])
        self.assertIn("min-runs", row["flag_reason"])
        self.assertEqual(report["flagged_count"], 0)

    def test_threshold_is_configurable(self):
        runs = [run("w", "failure", i) for i in range(10)] + [
            run("w", "success", 100 + i) for i in range(10)
        ]
        self.assertFalse(census.analyse(runs, {}, threshold=0.5)["flagged"])
        self.assertTrue(census.analyse(runs, {}, threshold=0.4)["flagged"])

    def test_near_miss_is_silent_but_not_flagged(self):
        runs = [run("w", "failure", i) for i in range(4)] + [
            run("w", "success", 10 + i) for i in range(6)
        ]
        row = census.analyse(runs, {})["workflows"][0]
        self.assertFalse(row["flagged"])
        self.assertIsNone(row["flag_reason"])

    def test_timed_out_counts_as_a_verdict_not_an_in_flight(self):
        runs = [run("w", "failure", 1), run("w", "timed_out", 2), run("w", None, 3)]
        row = census.analyse(runs, {})["workflows"][0]
        self.assertEqual(row["in_flight"], 1)
        self.assertEqual(row["other"], 1)  # timed_out is terminal but not "failure"
        self.assertEqual(row["denominator"], 2)


class LedgerTests(unittest.TestCase):
    def test_failing_steps_roll_up_and_sort_by_frequency(self):
        ledger = {
            "1": {"jobs": [{"conclusion": "failure", "steps_failed": ["Render-time gate (fail closed)"]}]},
            "2": {"jobs": [{"conclusion": "failure", "steps_failed": ["Render-time gate (fail closed)"]}]},
            "3": {"jobs": [{"conclusion": "success", "steps_failed": []}]},
            "4": {"jobs": [{"conclusion": "failure", "steps_failed": ["Gate acceptance tests"]}]},
        }
        runs = [run("hardening gates", "failure", i) for i in (1, 2, 4)]
        runs.append(run("hardening gates", "success", 3))
        row = census.analyse(runs, ledger)["workflows"][0]
        self.assertEqual(row["jobs_failed"], 3)
        self.assertEqual(row["jobs_terminal"], 4)
        self.assertEqual(row["failing_steps"][0]["step"], "Render-time gate (fail closed)")
        self.assertEqual(row["failing_steps"][0]["failures"], 2)
        self.assertEqual(row["failing_steps"][1]["step"], "Gate acceptance tests")

    def test_a_run_with_no_ledger_entry_contributes_no_jobs(self):
        row = census.analyse([run("w", "failure", 99)], {})["workflows"][0]
        self.assertEqual(row["jobs_total"], 0)
        self.assertEqual(row["failing_steps"], [])

    def test_ledger_loader_accepts_a_list_as_well_as_a_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            path.write_text(json.dumps({"runs": [{"run_id": "7", "jobs": []}]}))
            self.assertIn("7", census.load_ledger(path))
            path.write_text(json.dumps({"runs": {"8": {"jobs": []}}}))
            self.assertIn("8", census.load_ledger(path))


class InputShapeTests(unittest.TestCase):
    def test_accepts_the_gha_qa_repos_shape(self):
        payload = {
            "repos": [
                {"repo": "a/b", "runs": [{"run_id": 1, "workflow": "CI", "conclusion": "failure"}]},
                {"repo": "c/d", "runs": [{"run_id": 2, "workflow": "CI", "conclusion": "success"}]},
            ]
        }
        runs = census.normalise_runs(payload)
        self.assertEqual({r["repo"] for r in runs}, {"a/b", "c/d"})

    def test_accepts_a_raw_rest_page(self):
        payload = {
            "workflow_runs": [
                {"id": 5, "name": "CI", "conclusion": "failure", "head_branch": "main"}
            ]
        }
        [row] = census.normalise_runs(payload)
        self.assertEqual((row["run_id"], row["workflow"], row["branch"]), ("5", "CI", "main"))

    def test_accepts_a_flat_list(self):
        [row] = census.normalise_runs([{"run_id": 9, "workflow": "CI", "conclusion": "SUCCESS"}])
        self.assertEqual(row["conclusion"], "success")

    def test_the_same_run_from_two_payloads_is_counted_once(self):
        runs = [run("CI", "failure", 1), run("CI", "failure", 1)]
        self.assertEqual(census.analyse(runs, {})["workflows"][0]["runs"], 1)

    def test_runs_are_grouped_per_repo_not_merged_across_repos(self):
        runs = [run("gates", "failure", 1, repo="a/b"), run("gates", "success", 2, repo="c/d")]
        rows = census.analyse(runs, {})["workflows"]
        self.assertEqual(len(rows), 2)


class PersistenceTests(unittest.TestCase):
    def test_persistent_needs_the_flag_in_both_reports(self):
        first = census.analyse(hardening_gates_window(), {})
        second = census.analyse(hardening_gates_window(), {}, previous=first)
        self.assertTrue(second["workflows"][0]["persistent"])
        self.assertEqual(second["persistent_count"], 1)

    def test_a_newly_flagged_workflow_is_not_persistent(self):
        first = census.analyse([run("w", "success", i) for i in range(10)], {})
        second = census.analyse(
            [run("w", "failure", i) for i in range(10)], {}, min_runs=5, previous=first
        )
        self.assertTrue(second["workflows"][0]["flagged"])
        self.assertFalse(second["workflows"][0]["persistent"])

    def test_no_previous_report_means_nothing_is_persistent(self):
        report = census.analyse(hardening_gates_window(), {})
        self.assertEqual(report["persistent_count"], 0)


class LedgerWindowTests(unittest.TestCase):
    """The ledger is a run window in its own right, and must not be truncated by it."""

    def test_ledger_rows_stand_alone_as_a_window(self):
        ledger = {
            "1": {"run_id": "1", "repo": "o/r", "workflow": "gates", "conclusion": "failure"},
            "2": {"run_id": "2", "repo": "o/r", "workflow": "gates", "conclusion": "success"},
            "3": {"run_id": "3", "repo": "o/r", "workflow": "gates", "conclusion": None},
            "9": {"error": "api exploded", "jobs": []},  # no workflow -> must not crash
        }
        runs = census.runs_from_ledger(ledger)
        self.assertEqual(len(runs), 4)
        row = census.analyse(runs, ledger)["workflows"][0]
        self.assertEqual((row["runs"], row["in_flight"], row["denominator"]), (3, 1, 2))

    def test_cli_unions_payload_and_ledger_without_double_counting(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs_path = Path(tmp) / "runs.json"
            runs_path.write_text(json.dumps([run("gates", "failure", 1)]))
            ledger_path = Path(tmp) / "ledger.json"
            ledger_path.write_text(
                json.dumps(
                    {
                        "runs": {
                            "1": {"run_id": "1", "repo": "o/r", "workflow": "gates", "conclusion": "failure"},
                            "2": {"run_id": "2", "repo": "o/r", "workflow": "gates", "conclusion": "failure"},
                        }
                    }
                )
            )
            out = Path(tmp) / "census.json"
            proc = subprocess.run(
                (sys.executable, str(TOOL), "--runs-json", str(runs_path),
                 "--jobs-json", str(ledger_path), "--out", str(out), "--print-summary"),
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(json.loads(out.read_text())["window"]["runs"], 2)
            self.assertIn("ledger contributes 1 run", proc.stdout)


class ReportTests(unittest.TestCase):
    def test_report_is_json_serialisable_and_worst_first(self):
        runs = hardening_gates_window() + [
            run("CI", "failure", 500), run("CI", "success", 501)
        ]
        report = census.analyse(runs, {})
        json.dumps(report)  # must not raise
        self.assertEqual(report["workflows"][0]["workflow"], "hardening gates")
        self.assertIn("window", report)
        self.assertEqual(report["window"]["runs"], len(runs))

    def test_window_bounds_come_from_the_runs(self):
        runs = [
            run("w", "success", 1, created_at="2026-12-08T03:00:00Z"),
            run("w", "failure", 2, created_at="2026-12-08T05:00:00Z"),
        ]
        window = census.analyse(runs, {})["window"]
        self.assertEqual(window["first"], "2026-12-08T03:00:00Z")
        self.assertEqual(window["last"], "2026-12-08T05:00:00Z")


class CliTests(unittest.TestCase):
    def _payload(self, tmp):
        path = Path(tmp) / "runs.json"
        path.write_text(json.dumps({"repos": [{"repo": "o/r", "runs": hardening_gates_window()}]}))
        return path

    def test_writes_the_report_and_exits_zero_without_a_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "census.json"
            proc = subprocess.run(
                (sys.executable, str(TOOL), "--runs-json", str(self._payload(tmp)),
                 "--out", str(out), "--print-summary"),
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(out.read_text())
            self.assertEqual(report["flagged_count"], 1)
            self.assertIn("FLAGGED WORKFLOWS", proc.stdout)
            self.assertIn("81.6%", proc.stdout)

    def test_fail_on_flagged_turns_the_flag_into_an_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                (sys.executable, str(TOOL), "--runs-json", str(self._payload(tmp)),
                 "--fail-on-flagged"),
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_clean_window_exits_zero_even_with_fail_on_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs.json"
            runs.write_text(json.dumps([run("w", "success", i) for i in range(10)]))
            proc = subprocess.run(
                (sys.executable, str(TOOL), "--runs-json", str(runs), "--fail-on-flagged"),
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("FLAGGED WORKFLOWS: none", proc.stdout)

    def test_ledger_out_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_out = Path(tmp) / "ledger.json"
            subprocess.run(
                (sys.executable, str(TOOL), "--runs-json", str(self._payload(tmp)),
                 "--ledger-out", str(ledger_out)),
                capture_output=True, text=True, timeout=120, check=True,
            )
            self.assertIn("runs", json.loads(ledger_out.read_text()))

    def test_missing_runs_json_is_a_usage_error(self):
        proc = subprocess.run(
            (sys.executable, str(TOOL), "--runs-json", "/nonexistent/runs.json"),
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 2)


class CrossRepoTests(unittest.TestCase):
    """`hardening gates` lives in ANOTHER repo, so the census has to reach it and say when it cannot."""

    REVIEW = "eltonaguiar/antigravity_review_Nov192026"

    def test_each_repo_keeps_its_own_rate(self):
        runs = [run("hardening gates", "failure", i, repo=self.REVIEW) for i in range(1, 7)]
        runs += [run("CI", "success", 100 + i, repo="o/r") for i in range(6)]
        report = census.analyse(runs, {})
        self.assertEqual(
            [(r["repo"], r["workflow"]) for r in report["flagged"]],
            [(self.REVIEW, "hardening gates")],
        )
        self.assertEqual(report["window"]["runs"], 12)

    def _fake(self, unreadable):
        def collect(gh, repo, limit, workers=8, min_quota=200, ledger=None):
            if repo in unreadable:
                raise SystemExit("GET /repos/%s/actions/runs -> HTTP 404: Not Found" % repo)
            return [run("CI", "success", 1, repo=repo)], dict(ledger or {})

        return collect

    def _run_main(self, argv, unreadable):
        buf = io.StringIO()
        with unittest.mock.patch.object(census, "collect_live", side_effect=self._fake(unreadable)):
            with unittest.mock.patch.dict(os.environ, {"GH_TOKEN": "test-token"}):
                with contextlib.redirect_stdout(buf):
                    rc = census.main(argv)
        return rc, buf.getvalue()

    def test_an_unreadable_repo_is_fatal_without_the_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                self._run_main(
                    ["--repo", "o/r", "--repo", self.REVIEW, "--out", str(Path(tmp) / "c.json")],
                    {self.REVIEW},
                )

    def test_tolerate_records_the_skipped_repo_instead_of_dropping_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "census.json"
            rc, stdout = self._run_main(
                ["--repo", "o/r", "--repo", self.REVIEW, "--tolerate-repo-errors",
                 "--out", str(out), "--print-summary"],
                {self.REVIEW},
            )
            self.assertEqual(rc, 0)
            report = json.loads(out.read_text())
            self.assertEqual([s["repo"] for s in report["repos_skipped"]], [self.REVIEW])
            self.assertIn("HTTP 404", report["repos_skipped"][0]["reason"])
            self.assertEqual(report["repos"], ["o/r"])
            self.assertIn("SKIPPED REPOS", stdout)
            self.assertIn("repos: o/r", stdout)

    def test_every_repo_unreadable_is_a_usage_error_not_an_empty_census(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, _ = self._run_main(
                ["--repo", self.REVIEW, "--tolerate-repo-errors",
                 "--out", str(Path(tmp) / "census.json")],
                {self.REVIEW},
            )
            self.assertEqual(rc, 2)
            self.assertFalse((Path(tmp) / "census.json").exists())

    def test_the_schedule_itself_censuses_the_review_repo_with_the_pat(self):
        """The point of the flag: the CHRONIC flapper must appear in the scheduled report."""
        wf = (ROOT / ".github" / "workflows" / "gha-job-census.yml").read_text(encoding="utf-8")
        self.assertIn(self.REVIEW, wf)
        self.assertIn("secrets.GH_PAT", wf)
        self.assertIn("--tolerate-repo-errors", wf)
        self.assertIn("schedule:", wf)


if __name__ == "__main__":
    unittest.main(verbosity=2)
