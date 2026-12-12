"""The cycle-metrics runner must call the overfit validator's real entry point.

2026-12-12: cycle_metrics_runner imported ``run_validation`` (then ``main``)
from threshold_overfit_validator, but that module only exports
``run_walk_forward_validation``. So every cycle recorded
overfit_validator=error, ``modules_failed`` was never 0, the runner exited 1,
and alpha-engine-live's "Fail on incomplete cycle metrics" gate failed on
every schedule while "Compute institutional cycle metrics" showed success
under continue-on-error. The older test stubbed a module exposing the same
wrong name, so it could never catch this.
"""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALPHA = ROOT / "alpha_engine"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class OverfitEntryResolutionTest(unittest.TestCase):
    def test_resolves_the_real_module_entry_point(self):
        sys.path.insert(0, str(ALPHA))
        try:
            runner = _load(
                "cycle_metrics_runner_under_test",
                ALPHA / "cycle_metrics_runner.py",
            )
            entry = runner._resolve_overfit_entry()
        finally:
            sys.path.pop(0)
        self.assertTrue(callable(entry))
        self.assertEqual(entry.__name__, "run_walk_forward_validation")
        self.assertEqual(entry.__module__, "threshold_overfit_validator")

    def test_legacy_alias_is_still_accepted(self):
        sys.modules.pop("threshold_overfit_validator", None)
        with tempfile.TemporaryDirectory() as temp:
            legacy = Path(temp) / "threshold_overfit_validator.py"
            legacy.write_text("def run_validation():\n    return {}\n")
            sys.path.insert(0, temp)
            try:
                runner = _load(
                    "cycle_metrics_runner_legacy_under_test",
                    ALPHA / "cycle_metrics_runner.py",
                )
                entry = runner._resolve_overfit_entry()
            finally:
                sys.path.pop(0)
                sys.modules.pop("threshold_overfit_validator", None)
        self.assertEqual(entry.__name__, "run_validation")


if __name__ == "__main__":
    unittest.main()
