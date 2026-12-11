import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CycleMetricsFailureStatusTest(unittest.TestCase):
    def test_runner_reports_failed_module_with_nonzero_exit(self):
        for fail_scorecard in (False, True):
            with self.subTest(fail_scorecard=fail_scorecard), tempfile.TemporaryDirectory() as temp:
                tmp_path = Path(temp)
                shutil.copy(ROOT / "alpha_engine/cycle_metrics_runner.py", tmp_path)
                modules = {
                    "institutional_metrics.py": "def main(): return {}\n",
                    "drawdown_tracker.py": "def compute_all_drawdowns(): return {}\n",
                    "threshold_overfit_validator.py": "def run_validation(): return {}\n",
                    "institutional_scorecard.py": (
                        "def run_scorecard(): raise ValueError('bad scorecard')\n"
                        if fail_scorecard else "def run_scorecard(): return {}\n"
                    ),
                }
                for name, content in modules.items():
                    (tmp_path / name).write_text(content)

                result = subprocess.run(
                    [sys.executable, str(tmp_path / "cycle_metrics_runner.py")],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                summary = json.loads((tmp_path / "data/cycle_metrics_summary.json").read_text())

                self.assertEqual(result.returncode, int(fail_scorecard))
                self.assertEqual(summary["modules_failed"], int(fail_scorecard))
                self.assertEqual(
                    summary["module_status"]["scorecard"],
                    "error" if fail_scorecard else "ok",
                )

    def test_workflow_defers_metrics_failure_until_after_results_are_committed(self):
        workflow = (ROOT / ".github/workflows/alpha-engine-live.yml").read_text()
        metrics = workflow.split("- name: Compute institutional cycle metrics", 1)[1]
        metrics = metrics.split("- name: Verify audit sources staleness", 1)[0]
        self.assertIn("id: cycle_metrics", metrics)
        self.assertIn("continue-on-error: true", metrics)
        self.assertNotIn('|| echo "Cycle metrics runner failed', metrics)
        gate = workflow.split("- name: Fail on incomplete cycle metrics", 1)[1]
        self.assertIn("steps.cycle_metrics.outcome == 'failure'", gate)
        self.assertIn("exit 1", gate)
        self.assertLess(
            workflow.index("- name: Commit results"),
            workflow.index("- name: Fail on incomplete cycle metrics"),
        )
