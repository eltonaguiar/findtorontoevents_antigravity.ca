"""Unit tests for scripts/gha_step_outcome_report.py (no network).

The parsing function ``analyze_jobs`` is exercised against a checked-in JSON
fixture (``tests/fixtures/gha_step_outcome_jobs.json``) that models the jobs
endpoint shape: one job that concluded success with a failed step inside it
(the ``continue-on-error``-style mask), and one job that failed while the run
concluded success. No HTTP calls are made.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import gha_step_outcome_report as R  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "gha_step_outcome_jobs.json"


def _load_jobs():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["jobs"]


class TestAnalyzeJobs(unittest.TestCase):
    def test_masked_step_inside_success_job(self):
        findings = R.analyze_jobs(_load_jobs(), run_conclusion="success")
        masked = findings["masked_steps"]
        self.assertEqual(len(masked), 1)
        self.assertEqual(masked[0]["job"], "build")
        self.assertEqual(masked[0]["step"], "Lint")
        self.assertEqual(masked[0]["conclusion"], "failure")

    def test_failed_job_inside_success_run(self):
        findings = R.analyze_jobs(_load_jobs(), run_conclusion="success")
        failed = findings["failed_jobs"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["job"], "deploy")
        self.assertEqual(failed[0]["conclusion"], "failure")

    def test_no_run_conclusion_skips_failed_job_signal(self):
        # Without the run conclusion we cannot claim "job failed in a green run",
        # but the masked-step signal does not need it.
        findings = R.analyze_jobs(_load_jobs(), run_conclusion=None)
        self.assertEqual(findings["failed_jobs"], [])
        self.assertEqual(len(findings["masked_steps"]), 1)

    def test_table_lists_masked_step_and_failed_job(self):
        findings = R.analyze_jobs(_load_jobs(), run_conclusion="success")
        table = R.render_table(findings["masked_steps"], findings["failed_jobs"])
        self.assertIn("Masked step failures: 2", table)
        self.assertIn("build", table)
        self.assertIn("Lint", table)
        self.assertIn("deploy", table)


class TestStrictExit(unittest.TestCase):
    def test_strict_exits_one_when_masked_failure_exists(self):
        findings = R.analyze_jobs(_load_jobs(), run_conclusion="success")
        self.assertEqual(R.strict_exit(findings), 1)

    def test_strict_exits_zero_when_clean(self):
        clean = [
            {
                "name": "ok",
                "conclusion": "success",
                "steps": [{"name": "s", "conclusion": "success"}],
            }
        ]
        findings = R.analyze_jobs(clean, run_conclusion="success")
        self.assertEqual(R.strict_exit(findings), 0)


class TestEdgeCases(unittest.TestCase):
    def test_empty_jobs_yields_no_findings(self):
        findings = R.analyze_jobs([], run_conclusion="success")
        self.assertEqual(findings["masked_steps"], [])
        self.assertEqual(findings["failed_jobs"], [])

    def test_failed_step_in_failed_job_is_not_masked(self):
        # A step that failed inside a job that ALREADY failed is not "masked" —
        # it is a visible failure, not a silent green.
        jobs = [
            {
                "name": "boom",
                "conclusion": "failure",
                "steps": [{"name": "crash", "conclusion": "failure"}],
            }
        ]
        findings = R.analyze_jobs(jobs, run_conclusion="failure")
        self.assertEqual(findings["masked_steps"], [])


if __name__ == "__main__":
    unittest.main()
